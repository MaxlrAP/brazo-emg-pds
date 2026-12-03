"""Servidor de la Raspberry Pi.

1. Servidor de sockets TCP (puerto 5000): recibe las tramas del ESP32 por la red WiFi "PDS".
2. Aplica RQ^-1 y guarda la data en archivos CSV (carpeta sesiones/).
3. Procesa la señal con el filtro seleccionado, calcula la envolvente RMS, detecta
   comandos por umbrales y predice la envolvente 100 ms hacia adelante.
4. Muestra una tabla en la pantalla de la Raspberry Pi (terminal).
5. Servidor web (puerto 8080) para ver tablas y curvas desde el celular o la laptop,
   y descargar el reporte PDF de la sesión.

Uso:
    python3 servidor_emg.py                 # espera al ESP32
    python3 simulador_esp32.py 127.0.0.1    # (en otra terminal) para probar sin hardware
"""
import csv
import json
import os
import socket
import threading
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

import protocolo as pr
import procesamiento as pc

PUERTO_TCP = 5000
PUERTO_WEB = 8080
T_CALIBRACION = 5.0           # s de reposo al inicio para fijar los umbrales
AR_P, AR_H = 4, 2             # predictor: 4 envolventes pasadas, 2 pasos (100 ms) adelante
CARPETA = os.path.dirname(os.path.abspath(__file__))


class Sesion:
    """Estado compartido entre el hilo de sockets, la pantalla y el servidor web."""

    def __init__(self):
        self.lock = threading.Lock()
        os.makedirs(os.path.join(CARPETA, "sesiones"), exist_ok=True)
        base = os.path.join(CARPETA, "sesiones", datetime.now().strftime("sesion_%Y%m%d_%H%M%S"))
        self.ruta_muestras = base + "_muestras.csv"
        self.f_muestras = open(self.ruta_muestras, "w", newline="")
        self.f_bloques = open(base + "_bloques.csv", "w", newline="")
        self.f_eventos = open(base + "_eventos.csv", "w", newline="")
        self.w_muestras = csv.writer(self.f_muestras)
        self.w_bloques = csv.writer(self.f_bloques)
        self.w_eventos = csv.writer(self.f_eventos)
        self.w_muestras.writerow(["t_s", "seq", "ch1_mV", "ch2_mV"])
        self.w_bloques.writerow(["seq", "t_ms", "media1", "fe1", "sat1", "media2", "fe2", "sat2"])
        self.w_eventos.writerow(["t_s", "rms1_mV", "rms2_mV", "pred1_mV", "pred2_mV", "comando"])

        sos = pc.filtro_seleccionado()
        self.proc = [pc.ProcesadorCanal(sos) for _ in range(2)]
        self.detector = [None, None]
        self.rms_hist = [[], []]
        self.coef_ar = [None, None]
        self.seq_esperado = None
        self.bloques = self.perdidos = self.saturadas = 0
        self.inicio = None
        self.ultimo = time.time()
        self.cliente = "-"
        # buffers para la web y la pantalla
        self.vista = [deque(maxlen=5000), deque(maxlen=5000)]   # 5 s filtrados
        self.env = deque(maxlen=200)                            # 10 s de envolvente
        self.comandos = deque(maxlen=10)
        self.ultimo_cmd = "-"

    def recibir(self, trama):
        seq, t_ms, canales = pr.desempaquetar(trama)
        with self.lock:
            if self.inicio is None:
                self.inicio = t_ms
            if self.seq_esperado is not None and seq > self.seq_esperado:
                self.perdidos += seq - self.seq_esperado
            self.seq_esperado = seq + 1
            self.bloques += 1
            self.ultimo = time.time()

            # RQ^-1 y conversión a mV
            mv = [pr.rq_inversa(m, fe, yp) * pc.MV_POR_CUENTA for m, fe, _, yp in canales]
            self.saturadas += sum(c[2] for c in canales)
            t0 = (t_ms - self.inicio) / 1000.0
            for i in range(pr.N_BLOQUE):
                self.w_muestras.writerow([f"{t0 + i / pr.FS:.3f}", seq,
                                          f"{mv[0][i]:.1f}", f"{mv[1][i]:.1f}"])
            self.w_bloques.writerow([seq, t_ms] + [v for c in canales for v in c[:3]])

            # filtrado + envolvente RMS (4 valores por bloque, uno cada 50 ms)
            rms = []
            for c in range(2):
                y, r = self.proc[c].procesar(mv[c])
                self.vista[c].extend(y)
                rms.append(r)
            for k in range(len(rms[0])):
                t = t0 + (k + 1) * pc.PASO / pr.FS
                self._envolvente(t, rms[0][k], rms[1][k])

    def _envolvente(self, t, r1, r2):
        pred, cmd = [np.nan, np.nan], ""
        for c, r in enumerate((r1, r2)):
            h = self.rms_hist[c]
            h.append(r)
            if self.detector[c] is None and t >= T_CALIBRACION:
                reposo = np.array(h[4:])          # descarta el arranque del filtro
                self.detector[c] = pc.DetectorUmbral(reposo.mean(), reposo.std())
            elif self.detector[c] is not None:
                ev = self.detector[c].actualizar(r)
                if ev:
                    cmd = pc.COMANDOS[(c + 1, ev)]
            # el predictor se reajusta cada 10 s con toda la historia
            if len(h) >= 200 and len(h) % 200 == 0:
                self.coef_ar[c] = pc.ajustar_ar(h, AR_P, AR_H)
            if self.coef_ar[c] is not None:
                pred[c] = pc.predecir_ar(self.coef_ar[c], h[-AR_P:])
        if cmd:
            self.ultimo_cmd = cmd
            self.comandos.appendleft((round(t, 2), cmd))
        self.env.append((round(t, 2), r1, r2, pred[0], pred[1]))
        self.w_eventos.writerow([f"{t:.2f}", f"{r1:.2f}", f"{r2:.2f}",
                                 f"{pred[0]:.2f}", f"{pred[1]:.2f}", cmd])

    def estado(self):
        with self.lock:
            umbral = [None if d is None else [d.on, d.off] for d in self.detector]
            n = max(self.bloques * pr.N_BLOQUE, 1)
            return {
                "cliente": self.cliente,
                "conectado": time.time() - self.ultimo < 1.0,
                "bloques": self.bloques,
                "perdidos": self.perdidos,
                "saturadas_pct": 100 * self.saturadas / (2 * n),
                "calibrando": self.detector[0] is None,
                "umbral": umbral,
                "ultimo_cmd": self.ultimo_cmd,
                "comandos": list(self.comandos),
                "env": [[None if v != v else v for v in e] for e in self.env],   # NaN -> null
                "senal": [list(np.round(list(v)[::5], 1)) for v in self.vista],   # 200 Hz para la web
            }

    def cerrar(self):
        for f in (self.f_muestras, self.f_bloques, self.f_eventos):
            f.close()


def recibir_exacto(conn, n):
    datos = b""
    while len(datos) < n:
        parte = conn.recv(n - len(datos))
        if not parte:
            raise ConnectionError("el cliente cerró la conexión")
        datos += parte
    return datos


def hilo_sockets(sesion):
    """Servidor TCP: socket -> bind -> listen -> accept -> recv."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", PUERTO_TCP))
    srv.listen(1)
    while True:
        conn, addr = srv.accept()
        sesion.cliente = f"{addr[0]}:{addr[1]}"
        try:
            while True:
                trama = recibir_exacto(conn, pr.TAM_TRAMA)
                if trama[:2] != b"EM":                       # resincronizar si se desalinea
                    resto = trama[trama.find(b"EM"):] if b"EM" in trama else b""
                    trama = resto + recibir_exacto(conn, pr.TAM_TRAMA - len(resto))
                sesion.recibir(trama)
                sesion.f_muestras.flush()
        except (ConnectionError, OSError, ValueError) as e:
            print(f"\nConexión terminada: {e}")
        finally:
            conn.close()
            sesion.cliente = "-"


class Web(BaseHTTPRequestHandler):
    sesion = None

    def do_GET(self):
        if self.path == "/api/estado":
            cuerpo = json.dumps(self.sesion.estado())
            self._responder(cuerpo.encode(), "application/json")
        elif self.path == "/reporte.pdf":
            from reporte import generar
            self.sesion.f_muestras.flush()
            self.sesion.f_eventos.flush()
            self.sesion.f_bloques.flush()
            ruta = generar(self.sesion.ruta_muestras)
            with open(ruta, "rb") as f:
                self._responder(f.read(), "application/pdf")
        else:
            with open(os.path.join(CARPETA, "web", "index.html"), "rb") as f:
                self._responder(f.read(), "text/html; charset=utf-8")

    def _responder(self, cuerpo, tipo):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *args):
        pass


def ip_local():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.1.1", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def pantalla(sesion):
    """Tabla en la pantalla de la Raspberry Pi (equivale a 'T=, P=, H=' de la pizarra)."""
    e = sesion.estado()
    ult = e["env"][-1] if e["env"] else [0, 0, 0, None, None]
    fmt = lambda v: "  -  " if v is None or v != v else f"{v:6.1f}"
    print("\033[2J\033[H", end="")
    print("=== EMG -> ESP32 -> WiFi 'PDS' -> Raspberry Pi ===")
    print(f"ESP32: {e['cliente']:<22} Web: http://{ip_local()}:{PUERTO_WEB}")
    print(f"Bloques: {e['bloques']:<6} Perdidos: {e['perdidos']:<4} Saturadas: {e['saturadas_pct']:.2f} %")
    print("-" * 52)
    print(f"{'':12}{'RMS (mV)':>10}{'Pred. +100 ms':>15}{'Umbral on':>12}")
    for c in range(2):
        u = e["umbral"][c]
        print(f"Canal {c + 1:<6}{fmt(ult[1 + c]):>10}{fmt(ult[3 + c]):>15}{fmt(u[0] if u else None):>12}")
    print("-" * 52)
    print("CALIBRANDO: mantener el brazo en reposo..." if e["calibrando"]
          else f"Último comando: {e['ultimo_cmd']}")


def main():
    sesion = Sesion()
    Web.sesion = sesion
    threading.Thread(target=hilo_sockets, args=(sesion,), daemon=True).start()
    web = ThreadingHTTPServer(("0.0.0.0", PUERTO_WEB), Web)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    print(f"Esperando al ESP32 en el puerto {PUERTO_TCP}...")
    try:
        while True:
            time.sleep(1)
            pantalla(sesion)
    except KeyboardInterrupt:
        pass
    finally:
        sesion.cerrar()
        print(f"\nData guardada en {sesion.ruta_muestras}")


if __name__ == "__main__":
    main()
