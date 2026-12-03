"""Clasificadores de movimiento a partir de ventanas de 200 ms de los 2 canales filtrados.

Hay dos modelos y se pueden comparar en la página de entrenamiento:

1) LDA con características (recomendado con solo 2 sensores)
   De cada ventana y cada canal se calculan 5 números muy usados en EMG:
     MAV  = valor absoluto medio        (qué tan fuerte es la contracción)
     RMS  = valor eficaz                (también fuerza)
     WL   = longitud de la onda         (cuánto "se mueve" la señal)
     ZC   = cruces por cero             (qué tan rápida / de qué frecuencia es)
     SSC  = cambios de pendiente        (también frecuencia)
   Con 2 canales son 10 números por ventana. El LDA (análisis discriminante lineal)
   aprende un "promedio" de esos 10 números para cada movimiento y clasifica una
   ventana nueva según a qué promedio se parece más. Entrena en milisegundos y
   funciona bien con pocos ejemplos (unos 15-20 s por movimiento).

2) CNN 1D pequeña (red neuronal convolucional)
   Recibe la señal filtrada directamente (2 canales x 200 muestras) y aprende ella
   misma los "filtros" que distinguen cada movimiento:
     Conv1D (8 filtros de 9 muestras, paso 2) -> ReLU -> MaxPool(2)
     Conv1D (16 filtros de 5 muestras)        -> ReLU -> promedio en el tiempo
     Densa (16 -> número de clases)           -> Softmax (probabilidades)
   Tiene ~900 parámetros. Está escrita solo con numpy, así no hay que instalar
   TensorFlow (pesado en la Raspberry Pi). Necesita más ejemplos que el LDA.

Por qué el LDA es la opción por defecto: con solo 2 sensores la información que hay
es básicamente "cuánta actividad hay en cada canal y de qué frecuencia", y eso es
justo lo que miden las 5 características. La CNN tiene que descubrirlo sola y con
pocos datos se equivoca más. La CNN se deja para comparar (aporte del trabajo).
"""
import time

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

FS = 1000
N_VENTANA = 200       # 200 ms
PASO = 50             # una predicción cada 50 ms


def ventanas(seg, paso=PASO):
    """seg: (2, N) -> (M, 2, 200)."""
    seg = np.asarray(seg, float)
    if seg.shape[1] < N_VENTANA:
        return np.zeros((0, 2, N_VENTANA))
    v = sliding_window_view(seg, N_VENTANA, axis=1)[:, ::paso]   # (2, M, 200)
    return np.ascontiguousarray(v.transpose(1, 0, 2))


# ------------------------------------------------------------------ características
def caracteristicas(X):
    """X: (M, 2, 200) -> (M, 10): MAV, RMS, WL, ZC, SSC de cada canal."""
    X = np.asarray(X, float)
    eps = 0.05 * X.std(axis=2, keepdims=True) + 1e-9       # zona muerta para ZC y SSC
    mav = np.abs(X).mean(axis=2)
    rms = np.sqrt((X ** 2).mean(axis=2))
    d = np.diff(X, axis=2)
    wl = np.abs(d).sum(axis=2) / X.shape[2]
    zc = ((X[:, :, :-1] * X[:, :, 1:] < 0) & (np.abs(d) > eps)).mean(axis=2)
    ssc = ((d[:, :, :-1] * d[:, :, 1:] < 0) &
           ((np.abs(d[:, :, :-1]) > eps) | (np.abs(d[:, :, 1:]) > eps))).mean(axis=2)
    f = np.concatenate([np.log(mav + 1e-3), np.log(rms + 1e-3), np.log(wl + 1e-3), zc, ssc],
                       axis=1)
    return f


NOMBRES_CARAC = [f"{n} c{c}" for n in ("log MAV", "log RMS", "log WL", "ZC", "SSC")
                 for c in (1, 2)]


def softmax(z):
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


class ModeloLDA:
    tipo = "lda"

    def entrenar(self, X, y, n_clases, progreso=None):
        F = caracteristicas(X)
        self.mu_f = F.mean(axis=0)
        self.sd_f = F.std(axis=0) + 1e-6
        Z = (F - self.mu_f) / self.sd_f
        d = Z.shape[1]
        medias = np.zeros((n_clases, d))
        cov = np.zeros((d, d))
        for k in range(n_clases):
            Zk = Z[y == k]
            if len(Zk) == 0:
                continue
            medias[k] = Zk.mean(axis=0)
            cov += (Zk - medias[k]).T @ (Zk - medias[k])
        cov /= max(len(Z) - n_clases, 1)
        cov += 0.05 * np.trace(cov) / d * np.eye(d)       # "shrinkage": más estable con pocos datos
        icov = np.linalg.inv(cov)
        self.W = medias @ icov                           # (K, d)
        self.b = -0.5 * np.sum(self.W * medias, axis=1)  # (K,)
        presentes = np.bincount(y, minlength=n_clases) > 0
        self.b[~presentes] = -1e9
        if progreso:
            progreso(1, 1, None)

    def predecir_proba(self, X):
        Z = (caracteristicas(X) - self.mu_f) / self.sd_f
        return softmax(Z @ self.W.T + self.b)

    def guardar(self):
        return dict(mu_f=self.mu_f, sd_f=self.sd_f, W=self.W, b=self.b)

    def cargar(self, d):
        self.mu_f, self.sd_f, self.W, self.b = d["mu_f"], d["sd_f"], d["W"], d["b"]


# ------------------------------------------------------------------ CNN 1D en numpy
def _conv(X, W, b, stride):
    """X: (N, L, Cin); W: (Cout, Cin, k). Devuelve salida (N, Lout, Cout) y columnas."""
    k = W.shape[2]
    cols = sliding_window_view(X, k, axis=1)[:, ::stride]        # (N, Lout, Cin, k)
    N, Lout = cols.shape[:2]
    cols = cols.reshape(N, Lout, -1)
    return cols @ W.reshape(W.shape[0], -1).T + b, cols


def _conv_atras(dout, cols, W, X_shape, stride, necesita_dx=True):
    Cout, Cin, k = W.shape
    dW = np.einsum("nlo,nlc->oc", dout, cols).reshape(W.shape)
    db = dout.sum(axis=(0, 1))
    dX = None
    if necesita_dx:
        dcols = (dout @ W.reshape(Cout, -1)).reshape(dout.shape[0], dout.shape[1], Cin, k)
        dX = np.zeros(X_shape)
        Lout = dout.shape[1]
        for j in range(k):
            dX[:, j:j + stride * (Lout - 1) + 1:stride, :] += dcols[:, :, :, j]
    return dW, db, dX


class ModeloCNN:
    tipo = "cnn"
    K1, S1, C1 = 9, 2, 8
    K2, C2 = 5, 16

    def _iniciar(self, n_clases, rng):
        he = lambda fan_in, *s: rng.standard_normal(s) * np.sqrt(2.0 / fan_in)
        self.p = {
            "W1": he(2 * self.K1, self.C1, 2, self.K1), "b1": np.zeros(self.C1),
            "W2": he(self.C1 * self.K2, self.C2, self.C1, self.K2), "b2": np.zeros(self.C2),
            "W3": rng.standard_normal((self.C2, n_clases)) * np.sqrt(1.0 / self.C2),
            "b3": np.zeros(n_clases),
        }

    def _adelante(self, X):
        p = self.p
        x0 = (X / self.escala).transpose(0, 2, 1)                       # (N, 200, 2)
        z1, cols1 = _conv(x0, p["W1"], p["b1"], self.S1)               # (N, 96, 8)
        a1 = np.maximum(z1, 0)
        N, L1, C = a1.shape
        L1p = L1 // 2
        a1r = a1[:, :2 * L1p].reshape(N, L1p, 2, C)
        m1 = a1r.max(axis=2)                                           # (N, 48, 8)
        z2, cols2 = _conv(m1, p["W2"], p["b2"], 1)                     # (N, 44, 16)
        a2 = np.maximum(z2, 0)
        g = a2.mean(axis=1)                                            # (N, 16)
        logits = g @ p["W3"] + p["b3"]
        cache = (cols1, z1, a1r, m1, cols2, z2, g, L1)
        return logits, cache

    def predecir_proba(self, X):
        return softmax(self._adelante(np.asarray(X, float))[0])

    def entrenar(self, X, y, n_clases, progreso=None, epocas=40, lr=3e-3, lote=32):
        rng = np.random.default_rng(0)
        X = np.asarray(X, float)
        self.escala = X.std(axis=(0, 2)).reshape(1, 2, 1) + 1e-6
        self._iniciar(n_clases, rng)
        m = {k: np.zeros_like(v) for k, v in self.p.items()}
        v = {k: np.zeros_like(v) for k, v in self.p.items()}
        paso = 0
        Y = np.eye(n_clases)[y]
        for ep in range(epocas):
            orden = rng.permutation(len(X))
            perdida, aciertos = 0.0, 0
            for i in range(0, len(X), lote):
                idx = orden[i:i + lote]
                # aumento de datos: cada ejemplo con una ganancia distinta (+-25 %) por canal
                xb = X[idx] * rng.uniform(0.75, 1.25, (len(idx), 2, 1))
                logits, cache = self._adelante(xb)
                pr = softmax(logits)
                perdida += -np.sum(Y[idx] * np.log(pr + 1e-9))
                aciertos += np.sum(pr.argmax(1) == y[idx])
                grads = self._atras(pr - Y[idx], cache, len(idx))
                paso += 1
                for k in self.p:                                    # Adam
                    g = grads[k] + 1e-4 * self.p[k]
                    m[k] = 0.9 * m[k] + 0.1 * g
                    v[k] = 0.999 * v[k] + 0.001 * g * g
                    mh = m[k] / (1 - 0.9 ** paso)
                    vh = v[k] / (1 - 0.999 ** paso)
                    self.p[k] -= lr * mh / (np.sqrt(vh) + 1e-8)
            if progreso:
                progreso(ep + 1, epocas, {"perdida": perdida / len(X), "acc": aciertos / len(X)})

    def _atras(self, dlog, cache, N):
        p = self.p
        cols1, z1, a1r, m1, cols2, z2, g, L1 = cache
        dlog = dlog / N
        gr = {"W3": g.T @ dlog, "b3": dlog.sum(0)}
        dg = dlog @ p["W3"].T                                           # (N, 16)
        L2 = z2.shape[1]
        dz2 = np.repeat(dg[:, None, :] / L2, L2, axis=1) * (z2 > 0)
        gr["W2"], gr["b2"], dm1 = _conv_atras(dz2, cols2, p["W2"], m1.shape, 1)
        mask = a1r == a1r.max(axis=2, keepdims=True)                    # dónde estaba el máximo
        da1r = mask * dm1[:, :, None, :] / np.maximum(mask.sum(2, keepdims=True), 1)
        da1 = np.zeros(z1.shape)
        da1[:, :da1r.shape[1] * 2] = da1r.reshape(N, -1, z1.shape[2])
        dz1 = da1 * (z1 > 0)
        gr["W1"], gr["b1"], _ = _conv_atras(dz1, cols1, p["W1"], None, self.S1, False)
        return gr

    def guardar(self):
        return dict(escala=self.escala, **self.p)

    def cargar(self, d):
        self.escala = d["escala"]
        self.p = {k: d[k] for k in ("W1", "b1", "W2", "b2", "W3", "b3")}


MODELOS = {"lda": ModeloLDA, "cnn": ModeloCNN}


# ------------------------------------------------------------------ entrenamiento completo
def preparar_datos(grabaciones, n_clases):
    """Separa cada grabación: primer 75 % para entrenar y último 25 % para probar
    (con 200 ms de separación para que ninguna ventana de prueba se solape con una de
    entrenamiento). Así la exactitud se mide con datos que el modelo nunca vio."""
    Xtr, ytr, Xte, yte = [], [], [], []
    for g in grabaciones:
        seg, k = g["senal"], g["clase"]
        if k >= n_clases:
            continue
        n = seg.shape[1]
        corte = int(n * 0.75)
        a, b = ventanas(seg[:, :corte]), ventanas(seg[:, corte + N_VENTANA:])
        Xtr.append(a); ytr += [k] * len(a)
        Xte.append(b); yte += [k] * len(b)
    vacio = np.zeros((0, 2, N_VENTANA))
    return (np.concatenate(Xtr) if Xtr else vacio, np.array(ytr, int),
            np.concatenate(Xte) if Xte else vacio, np.array(yte, int))


def entrenar(tipo, grabaciones, n_clases, progreso=None):
    Xtr, ytr, Xte, yte = preparar_datos(grabaciones, n_clases)
    if len(Xtr) == 0:
        raise ValueError("No hay grabaciones")
    t0 = time.time()
    modelo = MODELOS[tipo]()
    modelo.entrenar(Xtr, ytr, n_clases, progreso)
    t_ent = time.time() - t0
    conf = np.zeros((n_clases, n_clases), int)
    acc = None
    if len(Xte):
        pred = modelo.predecir_proba(Xte).argmax(1)
        for r, q in zip(yte, pred):
            conf[r, q] += 1
        acc = float(np.mean(pred == yte))
    t0 = time.time()
    modelo.predecir_proba(Xtr[:1])
    t_pred = (time.time() - t0) * 1000
    return modelo, {"exactitud": acc, "confusion": conf.tolist(), "n_entrenamiento": len(Xtr),
                    "n_prueba": len(Xte), "t_entrenamiento_s": round(t_ent, 2),
                    "t_prediccion_ms": round(t_pred, 2)}
