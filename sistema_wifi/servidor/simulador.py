"""Simuladores para probar todo sin hardware.

- SensorSimulado: hace de ESP32 de sensores. Genera EMG de 2 canales parecido a la
  salida RAW del MyoWare (nivel DC ~1,65 V + EMG + interferencia de 60/180 Hz + deriva
  por movimiento de cables), arma las tramas (con RQ) y las envía por TCP igual que el
  ESP32 real. Cada "movimiento" tiene un patrón distinto en los 2 canales, para poder
  probar el entrenamiento del clasificador.
- BrazoSimulado: hace de ESP32 del brazo. Recibe las líneas "M ..." y contesta "P ...".

Uso por separado (desde otra PC de la red, o en otra terminal):
    python simulador.py                 busca al servidor por UDP (como el ESP32)
    python simulador.py 192.168.1.50    se conecta a esa IP
En ese modo el movimiento simulado cambia solo cada 4 s.
"""
import socket
import sys
import threading
import time

import numpy as np
from scipy import signal

import protocolo as P

# Canal 1 = flexores del antebrazo, canal 2 = bíceps.
# (nombre, amplitud canal 1, amplitud canal 2, banda de frecuencias del EMG)
MOVIMIENTOS = [
    ("Reposo", 0.0, 0.0, (40, 250)),
    ("Cerrar puño", 170.0, 25.0, (50, 300)),
    ("Doblar el codo", 30.0, 170.0, (30, 200)),
    ("Puño + codo", 150.0, 140.0, (40, 260)),
]


class GeneradorEMG:
    def __init__(self, semilla=1):
        self.rng = np.random.default_rng(semilla)
        self.n = 0
        self.mov = 0
        self.amp_actual = np.zeros(2)
        self.ganancia = np.ones(2)            # cada repetición es un poco distinta
        self.filtros = {}
        self.zi = {}

    def elegir(self, k):
        if k != self.mov:
            self.mov = k
            self.ganancia = self.rng.uniform(0.7, 1.3, 2)

    def _banda(self, ch, banda, ruido):
        clave = (ch, banda)
        if clave not in self.filtros:
            self.filtros[clave] = signal.butter(2, banda, btype="bandpass", fs=P.FS, output="sos")
            self.zi[clave] = np.zeros((self.filtros[clave].shape[0], 2))
        y, self.zi[clave] = signal.sosfilt(self.filtros[clave], ruido, zi=self.zi[clave])
        return y

    def bloque(self, n=P.N_BLOQUE):
        """Devuelve (2, n) en cuentas del ADC."""
        t = (self.n + np.arange(n)) / P.FS
        self.n += n
        _, a1, a2, banda = MOVIMIENTOS[self.mov]
        objetivo = np.array([a1, a2]) * self.ganancia
        sal = []
        for ch in range(2):
            # la amplitud sube/baja suave (~100 ms), como una contracción real
            amp = self.amp_actual[ch] + (objetivo[ch] - self.amp_actual[ch]) * \
                (1 - np.exp(-np.arange(1, n + 1) / 100))
            self.amp_actual[ch] = amp[-1]
            amp = amp * (1 + 0.25 * np.sin(2 * np.pi * 1.3 * t + ch))   # temblor natural
            emg = self._banda(ch, banda, self.rng.standard_normal(n)) * amp * 2.2
            x = (2048 + 5 * self.rng.standard_normal(n) + emg
                 + 22 * np.sin(2 * np.pi * 60 * t + 0.3 * ch)            # red eléctrica
                 + 6 * np.sin(2 * np.pi * 180 * t)                        # 3.er armónico
                 + 30 * np.sin(2 * np.pi * 0.4 * t + ch))                 # movimiento de cables
            sal.append(np.clip(np.round(x), 0, 4095))
        return np.array(sal)


class SensorSimulado(threading.Thread):
    def __init__(self, ip="127.0.0.1", puerto=P.PUERTO_SENSORES, auto_cambiar=False):
        super().__init__(daemon=True)
        self.ip, self.puerto = ip, puerto
        self.gen = GeneradorEMG()
        self.auto = auto_cambiar
        self.perder_cada = 0          # >0: no envía 1 de cada N tramas (prueba de pérdidas)

    def run(self):
        while True:
            try:
                s = socket.create_connection((self.ip, self.puerto), timeout=3)
                s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                print(f"[simulador] sensores conectados a {self.ip}:{self.puerto}")
                self._enviar(s)
            except OSError as e:
                print(f"[simulador] sin conexión con el servidor ({e}); reintento...")
                time.sleep(1)

    def _enviar(self, s):
        seq, t_ref = 0, time.time()
        while True:
            if self.auto:
                self.gen.elegir(int(time.time() / 4) % len(MOVIMIENTOS))
            adc = self.gen.bloque()
            if not (self.perder_cada and seq % self.perder_cada == 0 and seq):
                s.sendall(P.empaquetar_em(seq, int(seq * 200) & 0xFFFFFFFF, adc))
            seq += 1
            t_ref += P.N_BLOQUE / P.FS
            time.sleep(max(0.0, t_ref - time.time()))


class BrazoSimulado(threading.Thread):
    """Imita al ESP32 del brazo: mueve cada articulación hacia su objetivo a velocidad
    máxima fija y devuelve la posición."""
    VEL = np.array([60.0, 45.0, 45.0, 90.0])     # grados/s

    def __init__(self, ip="127.0.0.1", puerto=P.PUERTO_BRAZO):
        super().__init__(daemon=True)
        self.ip, self.puerto = ip, puerto
        self.pos = np.zeros(4)
        self.obj = np.zeros(4)

    def run(self):
        while True:
            try:
                s = socket.create_connection((self.ip, self.puerto), timeout=3)
                s.settimeout(0.05)
                print(f"[simulador] brazo conectado a {self.ip}:{self.puerto}")
                buf, t_ant, t_env = b"", time.time(), 0
                while True:
                    try:
                        datos = s.recv(1024)
                        if not datos:
                            raise OSError("cerrado")
                        buf += datos
                    except socket.timeout:
                        pass
                    *lineas, buf = buf.split(b"\n")
                    for l in lineas:
                        p = l.decode(errors="ignore").split()
                        if p and p[0] == "M" and len(p) == 5:
                            self.obj = np.array([float(v) for v in p[1:]])
                        elif p and p[0] == "H":
                            self.pos[:] = 0
                            self.obj[:] = 0
                    ahora = time.time()
                    dt, t_ant = ahora - t_ant, ahora
                    self.pos += np.clip(self.obj - self.pos, -self.VEL * dt, self.VEL * dt)
                    if ahora - t_env > 0.2:
                        s.sendall(("P " + " ".join(f"{v:.1f}" for v in self.pos) + "\n").encode())
                        t_env = ahora
            except OSError:
                time.sleep(1)


def buscar_servidor(timeout=30):
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    u.bind(("", P.PUERTO_DESCUBRIR))
    u.settimeout(timeout)
    print("Buscando al servidor (UDP 5005)...")
    datos, (ip, _) = u.recvfrom(64)
    u.close()
    print("Servidor encontrado en", ip, datos)
    return ip


if __name__ == "__main__":
    ip = sys.argv[1] if len(sys.argv) > 1 else buscar_servidor()
    SensorSimulado(ip, auto_cambiar=True).start()
    BrazoSimulado(ip).start()
    while True:
        time.sleep(1)
