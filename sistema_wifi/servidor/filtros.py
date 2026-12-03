"""Filtro de interferencia, envolvente RMS y detector por umbrales.

Filtro (el mismo que se eligió en el avance):
  1) Notch IIR de 2.o orden en 60 Hz y en 180 Hz (Q = 30): quita la interferencia de
     la red eléctrica (60 Hz en Perú) y su 3.er armónico, que son los picos que se ven
     en el espectro. Cada notch "muerde" solo unos 2 Hz alrededor de su frecuencia.
  2) Pasabanda Butterworth 20-450 Hz (4.o orden): debajo de 20 Hz quita el nivel DC
     (~1,65 V del MyoWare) y los artefactos de movimiento de los cables/electrodos;
     encima de 450 Hz quita ruido que ya no es EMG.
Todo se implementa como secciones de segundo orden (SOS) en cascada y se guarda el
estado interno (zi) entre bloques, así se filtra en tiempo real sin cortes.
"""
import numpy as np
from scipy import signal

FS = 1000
F_NOTCH = (60.0, 180.0)
Q_NOTCH = 30.0
BANDA = (20.0, 450.0)
N_RMS = 200               # ventana de la envolvente RMS (200 ms)
MV_POR_CUENTA = 3300.0 / 4095

# Detector por umbrales (Tabla VI)
T_MIN = 0.08              # s: menos que esto se ignora
T_SOST = 0.80             # s: más que esto es SOSTENIDA, menos es BREVE
T_REFRAC = 0.30           # s de tiempo muerto tras una contracción
HISTERESIS = 0.8
K_CAL = 5.0               # umbral = mediana + 5·desviación (MAD) en reposo...
FACTOR_MIN = 3.0          # ...y nunca menos de 3 veces el nivel de reposo


def disenar_filtro():
    secciones = []
    for f0 in F_NOTCH:
        b, a = signal.iirnotch(f0, Q_NOTCH, fs=FS)
        secciones.append(np.hstack([b, a]))
    sos_bp = signal.butter(2, BANDA, btype="bandpass", fs=FS, output="sos")
    return np.vstack(secciones + [sos_bp])


SOS = disenar_filtro()


def respuesta_filtro(n=512):
    """Respuesta en frecuencia (Hz, dB) para mostrarla en la web."""
    f, h = signal.sosfreqz(SOS, worN=n, fs=FS)
    return f.tolist(), (20 * np.log10(np.maximum(np.abs(h), 1e-6))).tolist()


class CanalEMG:
    """Filtro + envolvente + detector de contracciones de un canal."""

    def __init__(self, idx):
        self.idx = idx
        self.zi = None
        self.cola2 = np.zeros(N_RMS - 1)
        self.umbral = None
        self.estado = "reposo"
        self.t_ini = 0.0
        self.t_fin = -10.0
        self.sost_enviada = False

    def filtrar(self, x_mv):
        if self.zi is None:     # arranca el filtro "en régimen" con el primer valor
            self.zi = signal.sosfilt_zi(SOS) * x_mv[0]
        y, self.zi = signal.sosfilt(SOS, x_mv, zi=self.zi)
        c = np.concatenate([self.cola2, y ** 2])
        env = np.sqrt(np.convolve(c, np.ones(N_RMS) / N_RMS, mode="valid"))
        self.cola2 = c[-(N_RMS - 1):]
        return y, env

    def calibrar(self, env_reposo):
        e = np.asarray(env_reposo)
        med = np.median(e)
        desv = 1.4826 * np.median(np.abs(e - med))
        self.umbral = float(max(med + K_CAL * desv, FACTOR_MIN * med))
        self.estado = "reposo"

    def detectar(self, env, t0):
        """Devuelve lista de (t, 'breve' | 'sostenida')."""
        eventos = []
        if self.umbral is None:
            return eventos
        for n, e in enumerate(env):
            t = t0 + n / FS
            if self.estado == "reposo":
                if e > self.umbral and t - self.t_fin > T_REFRAC:
                    self.estado, self.t_ini, self.sost_enviada = "activo", t, False
            elif e > HISTERESIS * self.umbral:
                if not self.sost_enviada and t - self.t_ini >= T_SOST:
                    eventos.append((t, "sostenida"))
                    self.sost_enviada = True
            else:
                if not self.sost_enviada and t - self.t_ini >= T_MIN:
                    eventos.append((t, "breve"))
                self.estado, self.t_fin = "reposo", t
        return eventos
