"""Análisis de la señal EMG: tiempo, espectro, filtrado y envolvente RMS.

Genera las figuras para el informe/avance en la carpeta ./figuras.

Uso:
    python analisis.py emg_puno_cerrado_20261008_101500.csv
    python analisis.py --demo            # señal sintética para probar sin hardware

Requisitos: pip install numpy scipy matplotlib
"""
import argparse
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

FS = 1000.0        # Hz, igual que en el ESP32
F_RED = 60.0       # Hz, red eléctrica en Perú
BANDA = (20.0, 450.0)
VENTANA_RMS = 0.200  # s


def cargar(ruta):
    datos = np.genfromtxt(ruta, delimiter=",", names=True)
    t = (datos["t_us"] - datos["t_us"][0]) / 1e6
    return t, datos["ch1_mV"].astype(float), datos["ch2_mV"].astype(float)


def senal_demo(dur=8.0, seed=0):
    """EMG sintético: ruido de banda ancha modulado por 3 contracciones + 60 Hz + deriva + offset."""
    rng = np.random.default_rng(seed)
    t = np.arange(0, dur, 1 / FS)
    b, a = signal.butter(4, BANDA, btype="bandpass", fs=FS)
    emg = signal.lfilter(b, a, rng.normal(0, 1, t.size))
    activ = np.zeros_like(t)
    for ini in (1.0, 3.5, 6.0):
        activ += ((t > ini) & (t < ini + 1.2)).astype(float)
    x = 1650 + 300 * emg * (0.05 + activ) + 40 * np.sin(2 * np.pi * F_RED * t) + 60 * np.sin(2 * np.pi * 0.5 * t)
    return t, x, x * 0.6 + 1650 * 0.4


def disenar_filtros():
    b_notch, a_notch = signal.iirnotch(F_RED, Q=30, fs=FS)
    sos_bp = signal.butter(4, BANDA, btype="bandpass", fs=FS, output="sos")
    return (b_notch, a_notch), sos_bp


def procesar(x, filtros):
    (b_n, a_n), sos_bp = filtros
    x0 = x - np.mean(x)                          # 1) quitar DC
    x1 = signal.filtfilt(b_n, a_n, x0)           # 2) notch 60 Hz
    x2 = signal.sosfiltfilt(sos_bp, x1)          # 3) pasa-banda 20-450 Hz
    xr = np.abs(x2)                              # 4) rectificación
    n = int(VENTANA_RMS * FS)
    env = np.sqrt(np.convolve(x2 ** 2, np.ones(n) / n, mode="same"))  # 5) envolvente RMS
    return x0, x1, x2, xr, env


def caracteristicas(x2):
    """Características clásicas de EMG sobre una ventana ya filtrada."""
    f, p = signal.welch(x2, fs=FS, nperseg=256)
    acum = np.cumsum(p)
    return {
        "RMS (mV)": np.sqrt(np.mean(x2 ** 2)),
        "MAV (mV)": np.mean(np.abs(x2)),
        "WL (mV)": np.sum(np.abs(np.diff(x2))),
        "ZC": int(np.sum(np.diff(np.signbit(x2)) != 0)),
        "Frec. mediana (Hz)": f[np.searchsorted(acum, acum[-1] / 2)],
    }


def figuras(t, x, nombre_canal, salida, filtros):
    x0, x1, x2, xr, env = procesar(x, filtros)
    os.makedirs(salida, exist_ok=True)

    fig, ax = plt.subplots(3, 1, figsize=(10, 7), sharex=True)
    ax[0].plot(t, x0, lw=0.5); ax[0].set_title(f"{nombre_canal}: señal cruda (sin DC)")
    ax[1].plot(t, x2, lw=0.5, color="tab:orange"); ax[1].set_title("Filtrada: notch 60 Hz + pasa-banda 20–450 Hz")
    ax[2].plot(t, xr, lw=0.4, color="0.7", label="rectificada")
    ax[2].plot(t, env, lw=1.5, color="tab:red", label=f"envolvente RMS ({VENTANA_RMS*1000:.0f} ms)")
    ax[2].legend(loc="upper right"); ax[2].set_xlabel("Tiempo (s)")
    for a in ax: a.set_ylabel("mV"); a.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(salida, f"{nombre_canal}_tiempo.png"), dpi=200); plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 4))
    for s, lab in ((x0, "cruda"), (x1, "tras notch"), (x2, "tras pasa-banda")):
        f, p = signal.welch(s, fs=FS, nperseg=1024)
        ax.semilogy(f, p, lw=1, label=lab)
    ax.axvline(F_RED, color="k", ls="--", lw=0.8)
    ax.set_xlabel("Frecuencia (Hz)"); ax.set_ylabel("PSD (mV²/Hz)")
    ax.set_title(f"{nombre_canal}: densidad espectral de potencia (Welch)"); ax.legend(); ax.grid(alpha=0.3, which="both")
    fig.tight_layout(); fig.savefig(os.path.join(salida, f"{nombre_canal}_espectro.png"), dpi=200); plt.close(fig)
    return x2


def figura_filtros(salida, filtros):
    (b_n, a_n), sos_bp = filtros
    fig, ax = plt.subplots(figsize=(10, 4))
    w, h = signal.freqz(b_n, a_n, worN=4096, fs=FS)
    ax.plot(w, 20 * np.log10(np.abs(h) + 1e-12), label="Notch 60 Hz (Q=30)")
    w, h = signal.sosfreqz(sos_bp, worN=4096, fs=FS)
    ax.plot(w, 20 * np.log10(np.abs(h) + 1e-12), label="Butterworth orden 4, 20–450 Hz")
    ax.set_ylim(-60, 5); ax.set_xlabel("Frecuencia (Hz)"); ax.set_ylabel("Magnitud (dB)")
    ax.set_title("Respuesta en frecuencia de los filtros diseñados"); ax.legend(); ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(salida, "respuesta_filtros.png"), dpi=200); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--salida", default="figuras")
    args = ap.parse_args()
    if not args.demo and not args.csv:
        ap.error("indica un CSV o usa --demo")

    t, c1, c2 = senal_demo() if args.demo else cargar(args.csv)
    dt = np.diff(t)
    print(f"Muestras: {t.size}, duración: {t[-1]:.2f} s, fs efectiva: {1/np.median(dt):.0f} Hz, "
          f"jitter máx: {(dt.max() - dt.min()) * 1e6:.0f} us")

    os.makedirs(args.salida, exist_ok=True)
    filtros = disenar_filtros()
    figura_filtros(args.salida, filtros)
    for nombre, x in (("canal1", c1), ("canal2", c2)):
        x2 = figuras(t, x, nombre, args.salida, filtros)
        print(nombre, {k: round(float(v), 2) for k, v in caracteristicas(x2).items()})
    print(f"Figuras guardadas en ./{args.salida}/")


if __name__ == "__main__":
    main()
