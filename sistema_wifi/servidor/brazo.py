"""Modelo del brazo: brazo de robot humanoide que cuelga de un soporte de hombro,
con 4 articulaciones movidas por motores paso a paso.

  base   : giro del hombro (eje vertical)                        -90 .. 90 grados
  hombro : elevación del brazo hacia adelante (0 = colgando)       0 .. 90
  codo   : flexión del codo (0 = estirado)                         0 .. 130
  pinza  : mano (0 = abierta, 60 = cerrada)

La pose de inicio es el brazo colgando recto con la mano abierta (todo en 0).

El servidor guarda el ángulo OBJETIVO de cada articulación. Las acciones de la
clasificación lo van cambiando y se envía al ESP32 del brazo ("M b h c p"). El ESP32
mueve los motores hacia ese objetivo y contesta la posición real ("P b h c p").
Si no hay brazo conectado, el servidor simula el movimiento con las mismas velocidades
máximas, y eso es lo que se ve en la simulación 3D.
"""
import numpy as np

ARTICULACIONES = ["base", "hombro", "codo", "pinza"]
LIM_MIN = np.array([-90.0, 0.0, 0.0, 0.0])
LIM_MAX = np.array([90.0, 90.0, 130.0, 60.0])
VEL_MAX = np.array([60.0, 45.0, 45.0, 90.0])      # grados/s (igual que en el firmware)
VEL_JOG = np.array([35.0, 25.0, 30.0, 60.0])      # grados/s mientras se mantiene una acción

# Poses fijas (Tabla VI: 2 estaciones)
POSES = {
    "inicio": [0.0, 0.0, 0.0, 0.0],               # colgando recto, mano abierta
    "arriba": [None, 70.0, 60.0, None],           # None = no cambia esa articulación
    "abajo": [None, 15.0, 20.0, None],
}

# Acciones que se pueden asignar a cada clase del clasificador.
# (nombre visible, articulación, sentido) para movimiento continuo, o pose fija.
ACCIONES = {
    "quieto": ("Quieto", None, 0),
    "base_izq": ("Girar a la izquierda", 0, +1),
    "base_der": ("Girar a la derecha", 0, -1),
    "subir": ("Subir", "subir", +1),             # levanta el brazo y dobla el codo
    "bajar": ("Bajar", "subir", -1),
    "cerrar_pinza": ("Cerrar pinza", 3, +1),
    "abrir_pinza": ("Abrir pinza", 3, -1),
    "alternar_pinza": ("Abrir/cerrar pinza (alterna)", "alternar", 3),
    "estacion_arriba": ("Ir a estación arriba", "pose", "arriba"),
    "estacion_abajo": ("Ir a estación abajo", "pose", "abajo"),
}

# Tabla VI (modo umbrales): (canal, tipo) -> acción de pose / pinza
TABLA_VI = {
    (0, "breve"): "cerrar_pinza",
    (0, "sostenida"): "abrir_pinza",
    (1, "breve"): "estacion_arriba",
    (1, "sostenida"): "estacion_abajo",
}


class Brazo:
    def __init__(self):
        self.objetivo = np.array(POSES["inicio"], float)
        self.sim = self.objetivo.copy()           # posición simulada
        self.real = None                          # posición informada por el ESP32
        self.accion = "quieto"

    def pose(self, nombre):
        for i, v in enumerate(POSES[nombre]):
            if v is not None:
                self.objetivo[i] = v

    def accion_puntual(self, accion):
        """Para el modo umbrales y los botones: la acción se aplica de una vez."""
        _, art, sentido = ACCIONES[accion]
        if art == "pose":
            self.pose(sentido)
        elif art == "alternar":
            medio = (LIM_MIN[3] + LIM_MAX[3]) / 2
            self.objetivo[3] = LIM_MIN[3] if self.objetivo[3] > medio else LIM_MAX[3]
        elif accion == "cerrar_pinza":
            self.objetivo[3] = LIM_MAX[3]
        elif accion == "abrir_pinza":
            self.objetivo[3] = LIM_MIN[3]

    def paso(self, dt):
        """Llamado ~20 veces por segundo. Aplica la acción continua y simula."""
        _, art, sentido = ACCIONES.get(self.accion, ACCIONES["quieto"])
        if art == "pose":
            self.pose(sentido)
        elif art == "subir":                         # hombro y codo juntos
            self.objetivo[1] += sentido * VEL_JOG[1] * dt
            self.objetivo[2] += sentido * VEL_JOG[2] * dt
        elif art == "alternar":
            pass                                     # se aplica una sola vez (accion_puntual)
        elif art is not None:
            self.objetivo[art] += sentido * VEL_JOG[art] * dt
        self.objetivo = np.clip(self.objetivo, LIM_MIN, LIM_MAX)
        self.sim += np.clip(self.objetivo - self.sim, -VEL_MAX * dt, VEL_MAX * dt)

    def estado(self):
        return {
            "objetivo": [round(v, 1) for v in self.objetivo],
            "sim": [round(v, 1) for v in self.sim],
            "real": None if self.real is None else [round(v, 1) for v in self.real],
            "accion": self.accion,
        }
