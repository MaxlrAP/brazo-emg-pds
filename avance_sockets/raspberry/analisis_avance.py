"""Figuras y tablas del avance: RQ / RQ^-1, comparación de filtros y predicción.

Uso:
    python3 analisis_avance.py                       # con la señal sintética
    python3 analisis_avance.py sesiones/..._muestras.csv   # con una captura real
Salida: carpeta figuras_avance/ y resultados.json
"""
import json
import os
import sys
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import signal

import procesamiento as pc
import protocolo as pr

FS = pc.FS
SAL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figuras_avance")
plt.rcParams.update({"font.size": 7})


def guardar(fig, nombre):
    fig.tight_layout()
    fig.savefig(os.path.join(SAL, nombre), dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------ RQ y RQ^-1
def estudio_rq(adc):
    x = adc[:, 0]
    n = x.size // pr.N_BLOQUE * pr.N_BLOQUE
    x = x[:n]
    y = np.concatenate([pr.rq_inversa(*(lambda m, f, s, yp: (m, f, yp))(*pr.rq(b)))
                        for b in x.reshape(-1, pr.N_BLOQUE)])
    snr6 = pr.snr_db(x, y)

    # SNR vs bits por muestra (mismo procedimiento que recuantizacion_emg.m)
    filas = []
    qp_original = pr.QP
    for rp in range(2, 11):
        qp = 2 ** (rp - 1) - 1
        yy = []
        for b in x.reshape(-1, pr.N_BLOQUE):
            media = round(b.mean())
            xn = (b - media) / pr.FACTOR
            fe_q = max(np.ceil(min(np.abs(xn).max(), pr.FE_MAX) / pr.FE_MAX * pr.QFE), 1) * pr.FE_MAX / pr.QFE
            yy.append(media + np.clip(np.round(xn * qp / fe_q), -qp, qp) * fe_q / qp * pr.FACTOR)
        bits_bloque = 96 + 2 * (32 + pr.N_BLOQUE * rp)    # trama de 2 canales con rp bits empaquetados
        filas.append({"rp": rp, "snr": pr.snr_db(x, np.concatenate(yy)),
                      "fcomp": (pr.N_BLOQUE * 12) / (6 + pr.N_BLOQUE * rp),
                      "kbps": bits_bloque / 0.2 / 1000})

    t = np.arange(n) / FS
    fig, ax = plt.subplots(2, 1, figsize=(3.5, 4.2))
    k = slice(int(9.0 * FS), int(9.06 * FS))
    ax[0].plot(t[k] * 1000, x[k], "o", ms=2.5, color="0.4", label="Original (12 bits)")
    ax[0].step(t[k] * 1000, y[k], where="mid", color="C3", lw=1, label="Tras RQ$^{-1}$ (6 bits)")
    ax[0].set_xlabel("Tiempo (ms)")
    ax[0].set_ylabel("Cuentas del ADC")
    ax[0].set_title(f"Detalle de 60 ms (SNR = {snr6:.1f} dB)")
    ax[0].legend(fontsize=6)
    ax[0].grid(alpha=0.3)
    ax[1].plot([f["rp"] for f in filas], [f["snr"] for f in filas], "o-", color="C0")
    ax[1].axvline(6, color="C3", ls=":", lw=1)
    ax[1].set_xlabel("Bits por muestra (rp)")
    ax[1].set_ylabel("SNR (dB)")
    ax[1].set_title("SNR de la RQ por bloques")
    ax[1].grid(alpha=0.3)
    guardar(fig, "rq_snr.png")
    return {"snr_rp6": snr6, "tabla": filas}


# ------------------------------------------------------------------ filtros
class LMSRed:
    """Cancelador adaptativo de interferencia: resta una combinación de senos y
    cosenos de 60 y 180 Hz cuyos pesos se ajustan con el algoritmo LMS."""

    def __init__(self, mu=0.01):
        self.mu, self.w, self.n = mu, np.zeros(2 * len(pc.F_NOTCH)), 0

    def filtrar(self, x):
        out = np.empty_like(x)
        for i, v in enumerate(x):
            tt = (self.n + i) / FS
            r = np.concatenate([[np.sin(2 * np.pi * f * tt), np.cos(2 * np.pi * f * tt)]
                                for f in pc.F_NOTCH])
            e = v - self.w @ r
            self.w += 2 * self.mu * e * r
            out[i] = e
        self.n += x.size
        return out


def disenar_fir():
    # FIR por ventana de Kaiser con la misma especificación: rechazo de 40 dB en 60±1 Hz
    # y 180±1 Hz, banda de paso 20-450 Hz. El ancho de transición fija el orden.
    ntaps, beta = signal.kaiserord(40, 2.0 / (FS / 2))
    ntaps |= 1
    bandas = [20, 59, 61, 179, 181, 450]
    return signal.firwin(ntaps, bandas, pass_zero=False, window=("kaiser", beta), fs=FS)


def comparar_filtros(adc, reposo):
    x = adc[:, 0] * pc.MV_POR_CUENTA
    x = x - x.mean()
    rep = reposo[:, 0]
    sos = pc.filtro_seleccionado()
    sos_bp = signal.butter(2, pc.BANDA, btype="bandpass", fs=FS, output="sos")
    h_fir = disenar_fir()

    def medir(nombre, fn, mult, retardo_ms):
        t0 = time.perf_counter()
        y = fn(x)
        dt = time.perf_counter() - t0
        d = int(round(retardo_ms * FS / 1000))       # se compensa el retardo solo para medir
        y = np.r_[y[d:], np.zeros(d)]
        a = pc.analizar(y, rep)
        return {"filtro": nombre, "mult": mult, "retardo_ms": retardo_ms,
                "interf": a["Interferencia 60/120/180 Hz en reposo (% potencia)"],
                "snr": a["SNR contracción / reposo (dB)"],
                "tiempo_ms_por_s": 1000 * dt / (x.size / FS)}

    # retardo de grupo en 100 Hz (zona central de la potencia del EMG)
    def retardo_iir(s):
        w, gd = signal.group_delay(signal.sos2tf(s), w=[100], fs=FS)
        return float(gd[0]) / FS * 1000

    filas = [
        medir("IIR: notch 60/180 Hz + Butterworth (SOS)",
              lambda v: signal.sosfilt(sos, v), 5 * sos.shape[0], retardo_iir(sos)),
        medir(f"FIR Kaiser equivalente ({h_fir.size} coef.)",
              lambda v: signal.lfilter(h_fir, 1, v), h_fir.size, (h_fir.size - 1) / 2 / FS * 1000),
        medir("LMS adaptativo 60/180 Hz + Butterworth",
              lambda v: signal.sosfilt(sos_bp, LMSRed().filtrar(v)), 4 * 2 + 4 + 10, retardo_iir(sos_bp)),
    ]
    sin = pc.analizar(x, rep)
    filas.insert(0, {"filtro": "Sin filtro", "mult": 0, "retardo_ms": 0,
                     "interf": sin["Interferencia 60/120/180 Hz en reposo (% potencia)"],
                     "snr": sin["SNR contracción / reposo (dB)"], "tiempo_ms_por_s": 0})

    # respuesta en frecuencia
    fig, ax = plt.subplots(figsize=(3.5, 2.5))
    f, h = signal.sosfreqz(sos, worN=8192, fs=FS)
    ax.plot(f, 20 * np.log10(np.abs(h) + 1e-12), color="C0", lw=1.2, label="IIR seleccionado (4 SOS)")
    f2, h2 = signal.freqz(h_fir, worN=8192, fs=FS)
    ax.plot(f2, 20 * np.log10(np.abs(h2) + 1e-12), color="C1", lw=0.8, alpha=0.8,
            label=f"FIR Kaiser ({h_fir.size} coef.)")
    ax.set_ylim(-70, 5)
    ax.set_xlim(0, 500)
    ax.set_xlabel("Frecuencia (Hz)")
    ax.set_ylabel("Magnitud (dB)")
    ax.set_title("Respuesta en frecuencia")
    ax.legend(fontsize=6, loc="lower center")
    ax.grid(alpha=0.3)
    guardar(fig, "filtros_respuesta.png")

    # polos y ceros del filtro seleccionado
    z, p, _ = signal.sos2zpk(sos)
    fig, ax = plt.subplots(figsize=(2.6, 2.6))
    ax.add_patch(plt.Circle((0, 0), 1, fill=False, color="0.6", ls="--"))
    ax.plot(z.real, z.imag, "o", mfc="none", color="C0", label="Ceros")
    ax.plot(p.real, p.imag, "x", color="C3", label="Polos")
    ax.set_aspect("equal")
    ax.set_xlim(-1.3, 1.3)
    ax.set_ylim(-1.3, 1.3)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=6, loc="lower left")
    ax.set_title("Polos y ceros (filtro IIR)")
    guardar(fig, "filtro_polos_ceros.png")
    return filas, h_fir.size


# ------------------------------------------------------------------ predicción
def estudio_prediccion(adc):
    sos = pc.filtro_seleccionado()
    rms = []
    for c in range(2):
        p = pc.ProcesadorCanal(sos)
        r = []
        for b in (adc[:, c] * pc.MV_POR_CUENTA).reshape(-1, pr.N_BLOQUE):
            r += p.procesar(b)[1]
        rms.append(np.array(r[4:]))
    s = rms[1]                              # canal 2: contracciones sin saturación
    mitad = s.size // 2
    filas = []
    for h in (1, 2, 4):
        e_ar, e_pers = [], []
        for serie in (s,):
            coef = pc.ajustar_ar(serie[:mitad], 4, h)
            pred = np.array([pc.predecir_ar(coef, serie[n - 3:n + 1]) for n in range(mitad, serie.size - h)])
            real = serie[mitad + h:]
            e_ar.append(np.sqrt(np.mean((pred - real) ** 2)))
            e_pers.append(np.sqrt(np.mean((serie[mitad:serie.size - h] - real) ** 2)))
        filas.append({"h": h, "ms": h * pc.PASO, "rmse_ar": float(np.mean(e_ar)),
                      "rmse_pers": float(np.mean(e_pers))})

    coef = pc.ajustar_ar(s[:mitad], 4, 2)
    n = np.arange(mitad, s.size - 2)
    pred = np.array([pc.predecir_ar(coef, s[k - 3:k + 1]) for k in n])
    t = (n + 2 + 4 + 1) * pc.PASO / FS
    fig, ax = plt.subplots(figsize=(3.5, 2.4))
    ax.plot(t, s[n + 2], color="C0", lw=1.2, label="RMS real")
    ax.plot(t, pred, color="C3", ls="--", lw=1, label="Predicción a 100 ms (AR-4)")
    ax.set_xlabel("Tiempo (s)")
    ax.set_ylabel("RMS canal 2 (mV)")
    ax.set_title("Predicción de la envolvente (datos de prueba)")
    ax.legend(fontsize=6)
    ax.grid(alpha=0.3)
    guardar(fig, "prediccion_rms.png")
    return filas, coef.tolist()


def main():
    os.makedirs(SAL, exist_ok=True)
    if len(sys.argv) > 1:
        d = np.genfromtxt(sys.argv[1], delimiter=",", names=True)
        adc = np.column_stack([d["ch1_mV"], d["ch2_mV"]]) / pc.MV_POR_CUENTA
        adc = adc[: adc.shape[0] // pr.N_BLOQUE * pr.N_BLOQUE]
        env = np.sqrt(np.convolve(signal.sosfiltfilt(pc.filtro_seleccionado(), adc[:, 0] - adc[:, 0].mean()) ** 2,
                                  np.ones(200) / 200, "same"))
        reposo = np.repeat((env < np.percentile(env, 40) * 1.5)[:, None], 2, axis=1)
    else:
        adc, reposo = pc.senal_sintetica(30.0)
    res = {"rq": estudio_rq(adc)}
    res["filtros"], res["fir_taps"] = comparar_filtros(adc, reposo)
    res["prediccion"], res["coef_ar"] = estudio_prediccion(adc)
    with open(os.path.join(SAL, "resultados.json"), "w") as f:
        json.dump(res, f, indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
