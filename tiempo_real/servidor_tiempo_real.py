"""
Servidor EMG en tiempo real: ESP32 (USB) -> laptop -> pagina web local.

Uso:
    python servidor_tiempo_real.py COM3        (con el sensor; cambia COM3 por tu puerto)
    python servidor_tiempo_real.py --simular   (sin sensor, para probar la pagina)
Luego abre en el navegador:  http://localhost:8080

Requisitos:  pip install numpy scipy pyserial
El ESP32 usa el mismo sketch del paso 2 (timer a 1 kHz, "c1,c2" por linea, 921600 baudios).

Que hace, por cada bloque de 50 ms (50 muestras):
  1) Filtra cada canal: notch 60 Hz + pasabanda Butterworth 20-450 Hz (en tiempo real, guardando el estado).
  2) Calcula la envolvente RMS con ventana de 200 ms.
  3) Compara la envolvente con un umbral (calibrado en reposo) y detecta contracciones
     BREVES o SOSTENIDAS.
  4) Convierte cada contraccion en un comando del brazo (Tabla VI) y actualiza un brazo simulado.
  5) Envia todo a la pagina web (Server-Sent Events) unas 20 veces por segundo.
"""
import sys, time, json, threading, csv, os, queue
from collections import deque
from datetime import datetime
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

import numpy as np
from scipy import signal

# ----------------------------------------------------------------- parametros
FS = 1000            # frecuencia de muestreo (Hz)
BAUD = 921600
PUERTO_WEB = 8080
BLOQUE = 50          # muestras por bloque (50 ms)
N_RMS = 200          # ventana RMS: 200 ms
T_MIN = 0.08         # s: menos que esto se ignora (ruido)
T_SOST = 0.80        # s: si dura mas que esto es SOSTENIDA, si no BREVE
T_REFRAC = 0.30      # s: tiempo muerto despues de una contraccion
HISTERESIS = 0.8     # para "soltar" la envolvente debe bajar a 0.8*umbral
K_CAL = 5.0          # umbral = mediana + K * desviacion de la envolvente en reposo...
FACTOR_MIN = 3.0     # ...pero nunca menos de 3 veces el nivel de reposo
T_CAL = 3.0          # s de calibracion en reposo

# Tabla VI del informe: (canal, tipo) -> comando
TABLA_2_CANALES = {
    (0, 'breve'): 'CERRAR_PINZA',
    (0, 'sostenida'): 'ABRIR_PINZA',
    (1, 'breve'): 'SUBIR',
    (1, 'sostenida'): 'BAJAR',
}

# --------------------------------------------------------------------- filtros
_b, _a = signal.iirnotch(60, 30, fs=FS)
SOS = np.vstack([signal.tf2sos(_b, _a),
                 signal.butter(4, [20, 450], btype='bandpass', fs=FS, output='sos')])


class Canal:
    """Filtro + envolvente + detector de contracciones para un canal."""

    def __init__(self, idx):
        self.idx = idx
        self.zi = None                    # estado del filtro (se inicia con la 1a muestra)
        self.cola2 = np.zeros(N_RMS - 1)  # ultimas muestras^2 para la RMS
        self.umbral = None
        self.activo = True
        self.estado = 'reposo'
        self.t_ini = 0.0
        self.t_fin = -10.0
        self.sost_enviada = False

    def procesar(self, x):
        if self.zi is None:
            self.zi = signal.sosfilt_zi(SOS) * x[0]
        y, self.zi = signal.sosfilt(SOS, x, zi=self.zi)
        c = np.concatenate([self.cola2, y ** 2])
        env = np.sqrt(np.convolve(c, np.ones(N_RMS) / N_RMS, mode='valid'))
        self.cola2 = c[-(N_RMS - 1):]
        return y, env

    def detectar(self, env, t0):
        """Recorre la envolvente muestra a muestra. Devuelve lista de (t, tipo)."""
        eventos = []
        if self.umbral is None or not self.activo:
            self.estado = 'reposo'
            return eventos
        for n, e in enumerate(env):
            t = t0 + n / FS
            if self.estado == 'reposo':
                if e > self.umbral and t - self.t_fin > T_REFRAC:
                    self.estado, self.t_ini, self.sost_enviada = 'activo', t, False
            else:
                if e > HISTERESIS * self.umbral:
                    if not self.sost_enviada and t - self.t_ini >= T_SOST:
                        eventos.append((t, 'sostenida'))
                        self.sost_enviada = True
                else:
                    if not self.sost_enviada and t - self.t_ini >= T_MIN:
                        eventos.append((t, 'breve'))
                    self.estado, self.t_fin = 'reposo', t
        return eventos


class Brazo:
    """Primer modelo del brazo: 2 estaciones (abajo/arriba) y pinza (abierta/cerrada).
    Mas adelante, cada cambio de estado se traduce en pasos para los motores PaP."""

    def __init__(self):
        self.posicion = 'abajo'
        self.pinza = 'abierta'

    def aplicar(self, comando):
        if comando == 'CERRAR_PINZA':
            self.pinza = 'cerrada'
        elif comando == 'ABRIR_PINZA':
            self.pinza = 'abierta'
        elif comando == 'SUBIR':
            self.posicion = 'arriba'
        elif comando == 'BAJAR':
            self.posicion = 'abajo'

    def estado(self):
        return {'posicion': self.posicion, 'pinza': self.pinza}


# ------------------------------------------------------------ fuentes de datos
class FuenteSerial:
    """Lee el ESP32 por USB. Si el cable se mueve o el ESP32 se reinicia,
    no se cae: avisa y vuelve a conectarse solo."""

    def __init__(self, puerto):
        import serial
        self.serial = serial
        self.puerto = puerto
        self.ser = None
        self.buf = b''
        self.desconexiones = 0
        self.abrir()

    def abrir(self):
        while True:
            try:
                self.ser = self.serial.Serial(self.puerto, BAUD, timeout=0.05)
                time.sleep(0.5)
                self.ser.reset_input_buffer()
                self.buf = b''
                print(f'ESP32 conectado en {self.puerto}')
                return
            except self.serial.SerialException:
                print(f'Esperando al ESP32 en {self.puerto}... (revisa el cable USB)')
                time.sleep(1)

    def leer(self):
        """Devuelve todas las muestras (c1, c2) que hayan llegado."""
        try:
            self.buf += self.ser.read(self.ser.in_waiting or 1)
        except (self.serial.SerialException, OSError):
            self.desconexiones += 1
            print('Se perdio la conexion USB con el ESP32. Reconectando...')
            try:
                self.ser.close()
            except Exception:
                pass
            time.sleep(1)
            self.abrir()
            return []
        *lineas, self.buf = self.buf.split(b'\n')
        out = []
        for l in lineas:
            p = l.decode(errors='ignore').strip().split(',')
            if len(p) == 2 and p[0].isdigit() and p[1].isdigit():
                out.append((int(p[0]), int(p[1])))
        return out


class FuenteSimulada:
    """Imita la salida RAW del MyoWare: ~2048 + ruido + 60 Hz + rafagas de EMG."""
    GUION = [  # (inicio s, duracion s, canal) en un ciclo de 14 s
        (2.0, 0.25, 0), (4.5, 1.6, 0), (8.0, 0.25, 1), (10.5, 1.6, 1)]

    def __init__(self):
        self.n = 0
        self.t_real = time.time()
        self.rng = np.random.default_rng(1)

    def leer(self):
        ahora = time.time()
        faltan = int((ahora - self.t_real) * FS)
        if faltan <= 0:
            time.sleep(0.005)
            return []
        self.t_real += faltan / FS
        t = (self.n + np.arange(faltan)) / FS
        self.n += faltan
        sal = []
        for ch in (0, 1):
            amp = np.full(faltan, 4.0)
            tc = t % 14
            for ini, dur, c in self.GUION:
                if c == ch:
                    amp[(tc >= ini) & (tc < ini + dur)] = 180.0
            x = 2048 + amp * self.rng.standard_normal(faltan) + 15 * np.sin(2 * np.pi * 60 * t)
            sal.append(np.clip(x, 0, 4095).astype(int))
        return list(zip(sal[0], sal[1]))


# ------------------------------------------------------------- nucleo del sistema
class Sistema:
    def __init__(self, fuente):
        self.fuente = fuente
        self.canales = [Canal(0), Canal(1)]
        self.brazo = Brazo()
        self.un_canal = False          # modo 1 canal (solo tienes 3 electrodos)
        self.pendiente = []
        self.n_total = 0
        self.clientes = []
        self.lock = threading.Lock()
        self.cal = None                # lista de envolventes durante la calibracion
        self.cal_fin = 0
        self.log = deque(maxlen=30)
        self.grabando = None           # (archivo muestras, writer, archivo eventos, writer)
        self.fs_medida = 0.0
        self._cnt, self._t_cnt = 0, time.time()

    # -- comandos que llegan desde la pagina
    def calibrar(self):
        with self.lock:
            self.cal = [[], []]
            self.cal_fin = time.time() + T_CAL

    def comando(self, cmd, origen='manual'):
        self.brazo.aplicar(cmd)
        reg = {'hora': datetime.now().strftime('%H:%M:%S'), 'comando': cmd, 'origen': origen}
        self.log.appendleft(reg)
        if self.grabando:
            self.grabando[3].writerow([f'{self.n_total / FS:.3f}', origen, cmd])
        return reg

    def grabar(self, on):
        if on and not self.grabando:
            base = datetime.now().strftime('sesion_%Y%m%d_%H%M%S')
            fm = open(base + '_muestras.csv', 'w', newline='')
            fe = open(base + '_eventos.csv', 'w', newline='')
            wm, we = csv.writer(fm), csv.writer(fe)
            wm.writerow(['t', 'c1', 'c2', 'env1', 'env2'])
            we.writerow(['t', 'origen', 'comando'])
            self.grabando = (fm, wm, fe, we)
            print('Grabando en', base + '_*.csv')
        elif not on and self.grabando:
            self.grabando[0].close(); self.grabando[2].close()
            self.grabando = None

    # -- bucle principal
    def bucle(self):
        while True:
            self.pendiente += self.fuente.leer()
            while len(self.pendiente) >= BLOQUE:
                bloque = np.array(self.pendiente[:BLOQUE], dtype=float)
                self.pendiente = self.pendiente[BLOQUE:]
                self.procesar_bloque(bloque)

    def procesar_bloque(self, bloque):
        t0 = self.n_total / FS
        self.n_total += len(bloque)
        self._cnt += len(bloque)
        if time.time() - self._t_cnt >= 1.0:
            self.fs_medida = self._cnt / (time.time() - self._t_cnt)
            self._cnt, self._t_cnt = 0, time.time()

        msg = {'crudo': [], 'filt': [], 'env': []}
        with self.lock:
            for ch, canal in enumerate(self.canales):
                y, env = canal.procesar(bloque[:, ch])
                msg['crudo'].append([round(v) for v in bloque[:, ch]])
                msg['filt'].append([round(v, 1) for v in y])
                msg['env'].append([round(v, 1) for v in env])

                if self.cal is not None:
                    self.cal[ch].extend(env.tolist())
                    continue
                for t, tipo in canal.detectar(env, t0):
                    cmd = self.traducir(ch, tipo)
                    if cmd:
                        self.comando(cmd, origen=f'canal {ch + 1} ({tipo})')

            if self.cal is not None and time.time() >= self.cal_fin:
                for ch, canal in enumerate(self.canales):
                    e = np.array(self.cal[ch][N_RMS:])  # descarta el arranque
                    # mediana y MAD: no se "ensucian" si te mueves un instante al calibrar
                    med = np.median(e)
                    desv = 1.4826 * np.median(np.abs(e - med))
                    canal.umbral = float(max(med + K_CAL * desv, FACTOR_MIN * med))
                    canal.estado = 'reposo'
                self.cal = None

            if self.grabando:
                w = self.grabando[1]
                for n in range(len(bloque)):
                    w.writerow([f'{(t0 + n / FS):.3f}', int(bloque[n, 0]), int(bloque[n, 1]),
                                msg['env'][0][n], msg['env'][1][n]])

            msg['estado'] = {
                'umbral': [c.umbral for c in self.canales],
                'activo': [c.activo for c in self.canales],
                'contrayendo': [c.estado == 'activo' for c in self.canales],
                'calibrando': self.cal is not None,
                'un_canal': self.un_canal,
                'brazo': self.brazo.estado(),
                'log': list(self.log)[:12],
                'grabando': self.grabando is not None,
                'fs': round(self.fs_medida),
                'desconexiones': getattr(self.fuente, 'desconexiones', 0),
            }
        texto = 'data: ' + json.dumps(msg) + '\n\n'
        for q in list(self.clientes):
            try:
                q.put_nowait(texto)
            except queue.Full:
                pass

    def traducir(self, ch, tipo):
        if not self.un_canal:
            return TABLA_2_CANALES.get((ch, tipo))
        # Modo 1 canal: breve alterna la pinza, sostenida alterna la posicion
        if ch != 0:
            return None
        if tipo == 'breve':
            return 'ABRIR_PINZA' if self.brazo.pinza == 'cerrada' else 'CERRAR_PINZA'
        return 'BAJAR' if self.brazo.posicion == 'arriba' else 'SUBIR'


# ------------------------------------------------------------------ servidor web
CARPETA_WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')


def crear_handler(sis):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def responder(self, cuerpo, tipo='application/json'):
            datos = cuerpo.encode() if isinstance(cuerpo, str) else cuerpo
            self.send_response(200)
            self.send_header('Content-Type', tipo)
            self.send_header('Content-Length', str(len(datos)))
            self.end_headers()
            self.wfile.write(datos)

        def do_GET(self):
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path in ('/', '/index.html'):
                ruta = os.path.join(CARPETA_WEB, 'index.html')
                if not os.path.exists(ruta):   # tambien vale junto al .py
                    ruta = os.path.join(os.path.dirname(CARPETA_WEB), 'index.html')
                with open(ruta, 'rb') as f:
                    self.responder(f.read(), 'text/html; charset=utf-8')
            elif url.path == '/stream':
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-cache')
                self.end_headers()
                cola = queue.Queue(maxsize=100)
                sis.clientes.append(cola)
                try:
                    while True:
                        self.wfile.write(cola.get().encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass
                finally:
                    sis.clientes.remove(cola)
            elif url.path == '/api':
                acc = q.get('accion')
                if acc == 'calibrar':
                    sis.calibrar()
                elif acc == 'umbral':
                    with sis.lock:
                        sis.canales[int(q['canal'])].umbral = float(q['valor'])
                elif acc == 'activo':
                    with sis.lock:
                        sis.canales[int(q['canal'])].activo = q['valor'] == '1'
                elif acc == 'un_canal':
                    sis.un_canal = q['valor'] == '1'
                elif acc == 'grabar':
                    with sis.lock:
                        sis.grabar(q['valor'] == '1')
                elif acc == 'comando':
                    with sis.lock:
                        sis.comando(q['c'])
                self.responder('{"ok": true}')
            else:
                self.send_error(404)
    return Handler


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    fuente = FuenteSimulada() if sys.argv[1] == '--simular' else FuenteSerial(sys.argv[1])
    sis = Sistema(fuente)
    threading.Thread(target=sis.bucle, daemon=True).start()
    srv = None
    for puerto in (PUERTO_WEB, 8765, 5050, 8000, 9000):   # si uno esta ocupado/bloqueado, prueba otro
        try:
            srv = ThreadingHTTPServer(('0.0.0.0', puerto), crear_handler(sis))
            break
        except OSError:
            print(f'Puerto {puerto} ocupado o bloqueado por Windows, probando otro...')
    if srv is None:
        print('No se pudo abrir ningun puerto web.'); sys.exit(1)
    srv.daemon_threads = True
    print(f'Abre http://localhost:{puerto}   (Ctrl+C para salir)')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sis.grabar(False)


if __name__ == '__main__':
    main()
