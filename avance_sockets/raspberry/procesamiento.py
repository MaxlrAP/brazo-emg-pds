"""Procesamiento digital en la Raspberry Pi: filtro seleccionado, envolvente RMS,
umbrales, análisis de interferencia/distorsión/ruido y predicción de la envolvente.
"""
import numpy as np
from scipy import signal

FS = 1000.0
F_RED = 60.0              # Hz, red eléctrica en Perú
F_NOTCH = (60.0, 180.0)   # fundamental y 3.er armónico (los que aparecen en el espectro)
BANDA = (20.0, 450.0)     # banda útil del EMG de superficie
Q_NOTCH = 30.0
VENTANA_RMS = 200         # muestras (200 ms)
PASO = 50                 # la envolvente se actualiza cada 50 ms
MV_POR_CUENTA = 3300.0 / 4095


# ---------------------------------------------------------------- filtro elegido
def filtro_seleccionado():
    """Notch IIR de 2.º orden en 60 Hz y en 180 Hz + pasabanda Butterworth de 4.º orden,
    todo como secciones de segundo orden (SOS) en cascada."""
    secciones = []
    for f0 in F_NOTCH:
        b, a = signal.iirnotch(f0, Q_NOTCH, fs=FS)
        secciones.append(np.hstack([b, a]))
    sos_bp = signal.butter(2, BANDA, btype="bandpass", fs=FS, output="sos")
    return np.vstack(secciones + [sos_bp])


class ProcesadorCanal:
    """Filtra muestra a muestra (por bloques), conservando el estado del filtro
    entre bloques, y calcula la envolvente RMS de 200 ms cada 50 ms."""

    def __init__(self, sos):
        self.sos = sos
        self.zi = None
        self.buf = np.zeros(VENTANA_RMS)
        self.pend = np.zeros(0)

    def procesar(self, bloque_mv):
        x = np.asarray(bloque_mv, float)
        if self.zi is None:   # arranca el filtro en régimen con el nivel DC del primer bloque
            self.zi = signal.sosfilt_zi(self.sos) * x[0]
        y, self.zi = signal.sosfilt(self.sos, x, zi=self.zi)
        self.pend = np.concatenate([self.pend, y])
        rms = []
        while self.pend.size >= PASO:
            self.buf = np.concatenate([self.buf[PASO:], self.pend[:PASO]])
            self.pend = self.pend[PASO:]
            rms.append(np.sqrt(np.mean(self.buf ** 2)))
        return y, rms


class DetectorUmbral:
    """Umbral con histéresis y persistencia (sección de umbrales del informe)."""

    def __init__(self, mu, sigma, k_on=5.0, k_off=3.0, persistencia=2):
        self.on = mu + k_on * sigma
        self.off = mu + k_off * sigma
        self.persistencia = persistencia      # ventanas consecutivas (2 x 50 ms)
        self.activo = False
        self.cuenta = 0
        self.inicio = None
        self.t = 0

    def actualizar(self, rms):
        """Devuelve 'breve', 'sostenida' o None al terminar una contracción."""
        self.t += 1
        evento = None
        if not self.activo:
            self.cuenta = self.cuenta + 1 if rms > self.on else 0
            if self.cuenta >= self.persistencia:
                self.activo, self.inicio = True, self.t - self.persistencia
        elif rms < self.off:
            dur_ms = (self.t - self.inicio) * PASO
            evento = "sostenida" if dur_ms >= 1000 else "breve"
            self.activo, self.cuenta = False, 0
        return evento


COMANDOS = {(1, "breve"): "CERRAR PINZA", (1, "sostenida"): "ABRIR PINZA",
            (2, "breve"): "SUBIR", (2, "sostenida"): "BAJAR"}


# ---------------------------------------------------------------- análisis de la data
def potencia_banda(f, p, f1, f2):
    m = (f >= f1) & (f <= f2)
    return np.trapezoid(p[m], f[m])


def analizar(x_mv, reposo, sat_muestras=0, perdidos=0, total_bloques=1):
    """Indicadores de interferencia, distorsión y ruido de un canal (señal en mV).

    reposo: máscara booleana de las muestras en reposo. La interferencia y el ruido
    se miden en reposo, porque durante la contracción el EMG cubre las mismas frecuencias.
    """
    x = np.asarray(x_mv, float) - np.mean(x_mv)
    xr = x[reposo]
    f, p = signal.welch(xr, fs=FS, nperseg=1000)
    p_total = potencia_banda(f, p, 0, FS / 2)
    p_60 = sum(potencia_banda(f, p, k * F_RED - 1, k * F_RED + 1) for k in (1, 2, 3))
    p_baja = potencia_banda(f, p, 0, BANDA[0])
    ruido = np.sqrt(np.mean(xr ** 2))
    senal = np.sqrt(np.mean(x[~reposo] ** 2))
    return {
        "Interferencia 60/120/180 Hz en reposo (% potencia)": 100 * p_60 / p_total,
        "Deriva y artefactos < 20 Hz en reposo (% potencia)": 100 * p_baja / p_total,
        "Ruido total en reposo, RMS (mV)": ruido,
        "SNR contracción / reposo (dB)": 20 * np.log10(senal / ruido),
        "Muestras saturadas (%)": 100 * sat_muestras / x.size,
        "Bloques perdidos (%)": 100 * perdidos / max(total_bloques, 1),
    }


# ---------------------------------------------------------------- predicción
def ajustar_ar(serie, p=4, h=2):
    """Predictor lineal: estima rms[n+h] con las p últimas envolventes,
    por mínimos cuadrados. Devuelve los coeficientes (p + 1 con el sesgo)."""
    s = np.asarray(serie, float)
    filas = [np.r_[s[n - p + 1:n + 1][::-1], 1.0] for n in range(p - 1, s.size - h)]
    objetivo = s[p - 1 + h:]
    coef, *_ = np.linalg.lstsq(np.array(filas), objetivo, rcond=None)
    return coef


def predecir_ar(coef, ultimos):
    """ultimos: las p envolventes más recientes, de la más antigua a la más nueva."""
    p = float(np.dot(coef[:-1], np.asarray(ultimos)[::-1]) + coef[-1])
    return max(p, 0.0)          # una envolvente RMS no puede ser negativa


# ---------------------------------------------------------------- señal de prueba
def senal_sintetica(dur=30.0, seed=1):
    """EMG sintético de 2 canales en cuentas del ADC, con los problemas típicos:
    interferencia de 60 Hz y 180 Hz, deriva de línea de base, ruido blanco y una
    contracción fuerte que satura el ADC (distorsión por recorte).
    Devuelve (adc [N x 2], máscara de reposo [N x 2])."""
    rng = np.random.default_rng(seed)
    t = np.arange(0, dur, 1 / FS)
    sos = signal.butter(4, BANDA, btype="bandpass", fs=FS, output="sos")
    # (canal, inicio s, duración s, ganancia): breves y sostenidas en ambos canales
    # los primeros 5 s son de reposo (calibración de umbrales)
    contracciones = [(0, 6.0, 0.5, 1.0), (0, 8.5, 1.6, 1.0), (1, 12.5, 0.5, 1.0),
                     (1, 15.0, 1.6, 1.0), (0, 19.0, 0.5, 1.0), (1, 22.0, 1.8, 1.0),
                     (0, 26.5, 1.2, 4.0)]
    adc = np.zeros((t.size, 2))
    reposo = np.ones((t.size, 2), bool)
    for c in range(2):
        emg = signal.sosfilt(sos, rng.normal(0, 1, t.size))
        env = np.full(t.size, 0.04)
        for canal, ini, d, g in contracciones:
            if canal == c:
                m = (t >= ini) & (t < ini + d)
                env[m] += g * (0.8 + 0.2 * np.sin(2 * np.pi * 1.5 * t[m]))
                reposo[m, c] = False
        env = signal.sosfiltfilt(signal.butter(2, 8, fs=FS, output="sos"), env)
        fase = rng.uniform(0, 2 * np.pi)
        x = (2048 + 550 * emg * env
             + 45 * np.sin(2 * np.pi * F_RED * t + fase)            # interferencia de red
             + 12 * np.sin(2 * np.pi * 3 * F_RED * t + 2 * fase)    # 3.er armónico
             + 70 * np.sin(2 * np.pi * 0.3 * t)                     # deriva (movimiento)
             + rng.normal(0, 6, t.size))                            # ruido blanco
        adc[:, c] = np.clip(np.round(x), 0, 4095)                   # recorte del ADC
    return adc, reposo
