"""Reporte imprimible (PDF) de una sesión guardada en CSV.

Uso:
    python3 reporte.py sesiones/sesion_20261029_101500_muestras.csv
Genera, junto al CSV, la carpeta <sesion>_reporte/ con las figuras PNG y el PDF.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages
from scipy import signal

import procesamiento as pc

FS = pc.FS
plt.rcParams.update({"font.size": 7})


def cargar(ruta_muestras):
    d = np.genfromtxt(ruta_muestras, delimiter=",", names=True)
    x = np.column_stack([d["ch1_mV"], d["ch2_mV"]])
    base = ruta_muestras.replace("_muestras.csv", "")
    sat = perdidos = 0
    if os.path.exists(base + "_bloques.csv"):
        b = np.genfromtxt(base + "_bloques.csv", delimiter=",", names=True)
        b = np.atleast_1d(b)
        sat = (b["sat1"].sum(), b["sat2"].sum())
        perdidos = int(b["seq"][-1] - b["seq"][0] + 1 - b.size)
        total = int(b["seq"][-1] - b["seq"][0] + 1)
    else:
        sat, total = (0, 0), x.shape[0] // 200
    return d["t_s"], x, sat, perdidos, total


def envolvente(y, n=pc.VENTANA_RMS):
    return np.sqrt(np.convolve(y ** 2, np.ones(n) / n, mode="same"))


def mascara_reposo(env, t):
    cal = env[(t > 0.5) & (t < 5.0)]
    return env < cal.mean() + 3 * cal.std()


def analizar_sesion(t, x, sat, perdidos, total):
    sos = pc.filtro_seleccionado()
    zi = signal.sosfilt_zi(sos)[:, :, None] * (x[0] - x.mean(axis=0))
    y, _ = signal.sosfilt(sos, x - x.mean(axis=0), axis=0, zi=zi)
    filas = []
    for c in range(2):
        env = envolvente(y[:, c])
        rep = mascara_reposo(env, t)
        antes = pc.analizar(x[:, c], rep, sat[c], perdidos, total)
        despues = pc.analizar(y[:, c], rep, sat[c], perdidos, total)
        filas.append((antes, despues))
    return y, filas


def figuras(t, x, y, salida):
    os.makedirs(salida, exist_ok=True)
    rutas = []

    fig, ax = plt.subplots(2, 1, figsize=(3.5, 3.2), sharex=True)
    for c in range(2):
        ax[c].plot(t, x[:, c], lw=0.4, color="0.35")
        ax[c].set_ylabel(f"Canal {c + 1} (mV)")
        ax[c].grid(alpha=0.3)
    ax[0].set_title("Señal recibida (después de RQ$^{-1}$)")
    ax[1].set_xlabel("Tiempo (s)")
    fig.tight_layout()
    rutas.append(os.path.join(salida, "1_senal_recibida.png"))
    fig.savefig(rutas[-1], dpi=200)

    fig, ax = plt.subplots(figsize=(3.5, 2.5))
    f, p0 = signal.welch(x[:, 0] - x[:, 0].mean(), fs=FS, nperseg=1000)
    _, p1 = signal.welch(y[:, 0], fs=FS, nperseg=1000)
    ax.semilogy(f, p0, lw=0.8, color="0.55", label="Antes del filtro")
    ax.semilogy(f, p1, lw=0.9, color="C0", label="Después del filtro")
    for k in (1, 2, 3):
        ax.axvline(k * 60, color="C3", ls=":", lw=0.8)
    ax.axvspan(0, 20, color="C1", alpha=0.08)
    ax.set_xlim(0, 500)
    ax.set_xlabel("Frecuencia (Hz)")
    ax.set_ylabel("PSD (mV²/Hz)")
    ax.set_title("Espectro del canal 1 (rojo: 60, 120 y 180 Hz)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    rutas.append(os.path.join(salida, "2_espectro.png"))
    fig.savefig(rutas[-1], dpi=200)

    fig, ax = plt.subplots(2, 1, figsize=(3.5, 3.2), sharex=True)
    for c in range(2):
        env = envolvente(y[:, c])
        cal = env[(t > 0.5) & (t < 5.0)]
        ax[c].plot(t, y[:, c], lw=0.3, color="0.6", label="Filtrada")
        ax[c].plot(t, env, lw=1.2, color="C0", label="RMS 200 ms")
        ax[c].axhline(cal.mean() + 5 * cal.std(), color="C3", ls="--", lw=1, label="Umbral")
        ax[c].set_ylabel(f"Canal {c + 1} (mV)")
        ax[c].grid(alpha=0.3)
    ax[0].legend(fontsize=6, loc="upper left", ncol=3)
    ax[0].set_title("Señal filtrada, envolvente RMS y umbral")
    ax[1].set_xlabel("Tiempo (s)")
    fig.tight_layout()
    rutas.append(os.path.join(salida, "3_envolvente.png"))
    fig.savefig(rutas[-1], dpi=200)
    plt.close("all")
    return rutas


def generar(ruta_muestras):
    t, x, sat, perdidos, total = cargar(ruta_muestras)
    salida = ruta_muestras.replace("_muestras.csv", "_reporte")
    y, filas = analizar_sesion(t, x, sat, perdidos, total)
    rutas = figuras(t, x, y, salida)

    claves = list(filas[0][0].keys())
    tabla = [[k] + [f"{filas[c][i][k]:.2f}" if k in filas[c][i] else "-"
                    for c in range(2) for i in range(2)] for k in claves]
    enc = ["Indicador", "Canal 1 antes", "Canal 1 después", "Canal 2 antes", "Canal 2 después"]

    base = ruta_muestras.replace("_muestras.csv", "")
    cmds = []
    if os.path.exists(base + "_eventos.csv"):
        with open(base + "_eventos.csv") as f:
            next(f)
            cmds = [l.strip().split(",") for l in f if l.strip().split(",")[-1]]
    ruta_pdf = os.path.join(salida, "reporte.pdf")
    with PdfPages(ruta_pdf) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69))
        fig.text(0.5, 0.94, "Reporte de sesión EMG", ha="center", fontsize=16)
        fig.text(0.5, 0.91, os.path.basename(base), ha="center", fontsize=9, color="0.4")
        fig.text(0.1, 0.86, f"Duración: {t[-1]:.1f} s    Muestras por canal: {t.size}    "
                 f"Bloques perdidos: {perdidos} de {total}", fontsize=9)
        ax = fig.add_axes([0.05, 0.45, 0.9, 0.38])
        ax.axis("off")
        tb = ax.table(cellText=tabla, colLabels=enc, loc="upper center", cellLoc="center",
                      colWidths=[0.40, 0.15, 0.15, 0.15, 0.15])
        tb.auto_set_font_size(False)
        tb.set_fontsize(7)
        tb.scale(1, 1.5)
        ax.set_title("Interferencia, distorsión y ruido (antes y después del filtro)", fontsize=10)
        if cmds:
            ax2 = fig.add_axes([0.2, 0.05, 0.6, 0.35])
            ax2.axis("off")
            tb2 = ax2.table(cellText=[[c[0], c[-1]] for c in cmds[:20]],
                            colLabels=["t (s)", "Comando detectado"], loc="upper center")
            tb2.auto_set_font_size(False)
            tb2.set_fontsize(8)
            ax2.set_title("Comandos detectados", fontsize=10)
        pdf.savefig(fig)
        for r in rutas:
            fig = plt.figure(figsize=(8.27, 5.5))
            fig.figimage(plt.imread(r), resize=False)
            fig.set_size_inches(plt.imread(r).shape[1] / 200, plt.imread(r).shape[0] / 200)
            pdf.savefig(fig, dpi=200)
        plt.close("all")
    return ruta_pdf


if __name__ == "__main__":
    print(generar(sys.argv[1]))
