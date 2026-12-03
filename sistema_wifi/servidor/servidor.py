"""Servidor del brazo EMG por WiFi (corre igual en una laptop con Windows y en la Raspberry Pi).

  ESP32 de sensores --TCP 5000--> SERVIDOR --TCP 5001--> ESP32 del brazo
                                     |
                                     +--HTTP 8080--> página web (laptop, celular, tablet)

Uso:
    python servidor.py              espera a los ESP32 reales
    python servidor.py --simular    sin hardware: simula los 2 MyoWare y el brazo
Luego abre en el navegador la dirección que aparece en la terminal
(por ejemplo http://localhost:8080 o, desde el celular, http://192.168.x.x:8080).

Requisitos: Python 3.9+, numpy y scipy  (pip install -r requirements.txt)

Qué hace con cada trama de 200 ms que llega del ESP32:
  1) RQ^-1 (si la trama viene recuantizada) -> cuentas del ADC -> mV.
  2) Filtro de interferencia: notch 60 y 180 Hz + pasabanda 20-450 Hz (filtros.py).
  3) Envolvente RMS de 200 ms.
  4) Según el modo:
       - Clasificador: ventanas de 200 ms cada 50 ms -> modelo (LDA o CNN) -> clase ->
         acción del brazo mientras se mantenga el movimiento.
       - Umbrales: contracción breve/sostenida en cada canal -> Tabla VI.
       - Manual: botones de la página.
  5) Envía a la página las señales, la predicción y la posición del brazo.
"""
import argparse
import csv
import json
import os
import queue
import re
import shutil
import unicodedata
import socket
import threading
import time
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

import numpy as np

import brazo as B
import clasificador as C
import filtros as F
import protocolo as P
import simulador as SIM

CARPETA = os.path.dirname(os.path.abspath(__file__))
CARPETA_WEB = os.path.join(CARPETA, "web")
CARPETA_DATOS = os.path.join(CARPETA, "datos")
CARPETA_SESIONES = os.path.join(CARPETA, "sesiones")
PUERTOS_WEB = (8080, 8765, 5050, 8000)
T_CAL = 3.0
UMBRAL_CONFIANZA = 0.6       # por debajo de esto el brazo se queda quieto
N_SUAVIZADO = 4              # se promedian las últimas 4 predicciones (200 ms)
DESCARTE_INICIO = 300        # ms que se descartan al inicio de cada grabación (reacción)

# Ubicación de los sensores: MyoWare 1 en los FLEXORES del antebrazo (GPIO34) y
# MyoWare 2 en el BÍCEPS (GPIO35). Con 2 canales, los movimientos más fáciles de separar son:
# ninguno activo, solo flexores, solo bíceps y los dos a la vez.
CLASES_INICIALES = [
    {"nombre": "Reposo", "accion": "quieto",
     "ayuda": "Brazo apoyado y relajado, mano suelta."},
    {"nombre": "Cerrar puño", "accion": "alternar_pinza",
     "ayuda": "Aprieta el puño con fuerza media sin doblar el codo (activa los flexores, canal 1)."},
    {"nombre": "Doblar el codo", "accion": "subir",
     "ayuda": "Sube el antebrazo doblando el codo, con la mano relajada (activa el bíceps, canal 2)."},
    {"nombre": "Puño + codo", "accion": "bajar",
     "ayuda": "Aprieta el puño y dobla el codo a la vez (activa los dos canales)."},
]
CARPETA_USUARIOS = os.path.join(CARPETA_DATOS, "usuarios")


def carpeta_de(nombre):
    """Nombre de carpeta seguro a partir del nombre del usuario."""
    limpio = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    limpio = re.sub(r"[^A-Za-z0-9_-]+", "_", limpio).strip("_").lower()
    return limpio or "usuario"


def listar_usuarios():
    usuarios = []
    if os.path.isdir(CARPETA_USUARIOS):
        for d in sorted(os.listdir(CARPETA_USUARIOS)):
            ruta = os.path.join(CARPETA_USUARIOS, d, "perfil.json")
            try:
                with open(ruta, encoding="utf-8") as f:
                    usuarios.append(json.load(f)["nombre"])
            except (OSError, KeyError, ValueError):
                pass
    return usuarios


def migrar_datos_antiguos():
    """La versión anterior guardaba todo directo en datos/. Se mueve a un perfil."""
    viejo = os.path.join(CARPETA_DATOS, "clases.json")
    if not os.path.exists(viejo):
        return
    nombre = "Maxlr"
    destino = os.path.join(CARPETA_USUARIOS, carpeta_de(nombre))
    os.makedirs(destino, exist_ok=True)
    for f in ("clases.json", "dataset.npz", "modelo.npz", "modelo.json"):
        if os.path.exists(os.path.join(CARPETA_DATOS, f)):
            shutil.move(os.path.join(CARPETA_DATOS, f), os.path.join(destino, f))
    with open(os.path.join(destino, "perfil.json"), "w", encoding="utf-8") as f:
        json.dump({"nombre": nombre}, f, ensure_ascii=False)
    with open(os.path.join(CARPETA_DATOS, "usuario_actual.txt"), "w", encoding="utf-8") as f:
        f.write(nombre)
    print(f"Datos anteriores movidos al perfil «{nombre}»")


def ips_locales():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


class Sistema:
    def __init__(self, simulado=False):
        self.lock = threading.RLock()
        self.simulado = simulado
        self.sim_sensor = None
        self.clientes = []
        self.canales = [F.CanalEMG(0), F.CanalEMG(1)]
        self.brazo = B.Brazo()
        self.modo = "clasificador"
        self.clases = [dict(c) for c in CLASES_INICIALES]
        self.grabaciones = []
        self.sig_id = 1
        self.modelo = None
        self.modelo_info = None
        self.entrenando = None
        self.grab = None
        self.hist = np.zeros((2, C.N_VENTANA - 1))
        self.probs_hist = deque(maxlen=N_SUAVIZADO)
        self.pred = None
        self.clase_estable = None
        self.cal = None
        self.log = deque(maxlen=40)
        self.csv = None
        self.n_total = 0
        self.sensor = {"conectado": False, "ip": None, "tramas": 0, "perdidas": 0,
                       "rq": True, "saturadas": 0, "fs": 0.0}
        self._ult_seq = None
        self._cnt = (0, time.time())
        self.arm_sock = None
        self.arm_ip = None
        migrar_datos_antiguos()
        try:
            with open(os.path.join(CARPETA_DATOS, "usuario_actual.txt"), encoding="utf-8") as f:
                nombre = f.read().strip()
        except OSError:
            nombre = ""
        usuarios = listar_usuarios()
        if nombre not in usuarios:
            nombre = usuarios[0] if usuarios else "Usuario 1"
        self.elegir_usuario(nombre)

    # ------------------------------------------------------------ persistencia
    @property
    def carpeta(self):
        return os.path.join(CARPETA_USUARIOS, carpeta_de(self.usuario))

    def elegir_usuario(self, nombre):
        """Cambia de perfil: cada usuario tiene sus movimientos, grabaciones y modelo."""
        nombre = nombre.strip()[:30] or "Usuario 1"
        self.usuario = nombre
        self.clases = [dict(c) for c in CLASES_INICIALES]
        self.grabaciones, self.sig_id = [], 1
        self.modelo, self.modelo_info, self.pred, self.grab = None, None, None, None
        self.probs_hist.clear()
        self.clase_estable = None
        os.makedirs(self.carpeta, exist_ok=True)
        ruta = os.path.join(self.carpeta, "perfil.json")
        if not os.path.exists(ruta):
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump({"nombre": nombre}, f, ensure_ascii=False)
        with open(os.path.join(CARPETA_DATOS, "usuario_actual.txt"), "w", encoding="utf-8") as f:
            f.write(nombre)
        self.cargar()
        if not os.path.exists(os.path.join(self.carpeta, "clases.json")):
            self.guardar_dataset()
        print(f"Usuario: {nombre}  (datos en {self.carpeta})")

    def guardar_dataset(self):
        os.makedirs(self.carpeta, exist_ok=True)
        with open(os.path.join(self.carpeta, "clases.json"), "w", encoding="utf-8") as f:
            json.dump(self.clases, f, ensure_ascii=False, indent=1)
        if self.grabaciones:
            np.savez_compressed(
                os.path.join(self.carpeta, "dataset.npz"),
                senal=np.concatenate([g["senal"] for g in self.grabaciones], axis=1),
                longitudes=np.array([g["senal"].shape[1] for g in self.grabaciones]),
                clases=np.array([g["clase"] for g in self.grabaciones]),
                horas=np.array([g["hora"] for g in self.grabaciones]))
        else:
            try:
                os.remove(os.path.join(self.carpeta, "dataset.npz"))
            except OSError:
                pass

    def guardar_modelo(self):
        os.makedirs(self.carpeta, exist_ok=True)
        ruta = os.path.join(self.carpeta, "modelo.npz")
        if self.modelo is None:
            for r in (ruta, ruta.replace(".npz", ".json")):
                try:
                    os.remove(r)
                except OSError:
                    pass
            return
        np.savez(ruta, **self.modelo.guardar())
        with open(ruta.replace(".npz", ".json"), "w", encoding="utf-8") as f:
            json.dump(self.modelo_info, f, ensure_ascii=False, indent=1)

    def cargar(self):
        try:
            with open(os.path.join(self.carpeta, "clases.json"), encoding="utf-8") as f:
                self.clases = json.load(f)
            d = np.load(os.path.join(self.carpeta, "dataset.npz"))
            ini = 0
            for L, k, h in zip(d["longitudes"], d["clases"], d["horas"]):
                self.grabaciones.append({"id": self.sig_id, "clase": int(k), "hora": str(h),
                                         "senal": d["senal"][:, ini:ini + L]})
                self.sig_id += 1
                ini += L
            print(f"Cargadas {len(self.grabaciones)} grabaciones de {self.usuario}")
        except (OSError, KeyError, ValueError):
            pass
        try:
            with open(os.path.join(self.carpeta, "modelo.json"), encoding="utf-8") as f:
                info = json.load(f)
            m = C.MODELOS[info["tipo"]]()
            m.cargar(np.load(os.path.join(self.carpeta, "modelo.npz")))
            self.modelo, self.modelo_info = m, info
            print(f"Modelo {info['tipo'].upper()} cargado")
        except (OSError, KeyError, ValueError):
            pass

    # ------------------------------------------------------------ envío a la página
    def publicar(self, msg):
        texto = "data: " + json.dumps(msg, separators=(",", ":")) + "\n\n"
        for q in list(self.clientes):
            try:
                q.put_nowait(texto)
            except queue.Full:
                pass

    def registrar(self, texto):
        reg = {"hora": datetime.now().strftime("%H:%M:%S"), "texto": texto}
        self.log.appendleft(reg)
        if self.csv:
            self.csv[3].writerow([f"{self.n_total / P.FS:.3f}", texto])

    def estado(self):
        with self.lock:
            n_por_clase = [0] * len(self.clases)
            seg_por_clase = [0.0] * len(self.clases)
            for g in self.grabaciones:
                if g["clase"] < len(self.clases):
                    n_por_clase[g["clase"]] += 1
                    seg_por_clase[g["clase"]] += g["senal"].shape[1] / P.FS
            return {
                "tipo": "estado",
                "sensor": dict(self.sensor),
                "brazo_conectado": self.arm_sock is not None,
                "brazo_ip": self.arm_ip,
                "modo": self.modo,
                "usuario": self.usuario,
                "usuarios": listar_usuarios(),
                "carpeta_datos": os.path.relpath(self.carpeta, CARPETA),
                "clases": [dict(c, n=n_por_clase[i], segundos=round(seg_por_clase[i], 1))
                           for i, c in enumerate(self.clases)],
                "grabaciones": [{"id": g["id"], "clase": g["clase"], "hora": g["hora"],
                                 "segundos": round(g["senal"].shape[1] / P.FS, 1)}
                                for g in self.grabaciones[-60:]],
                "modelo": self.modelo_info,
                "entrenando": self.entrenando,
                "grabando": None if not self.grab else {
                    "clase": self.grab["clase"],
                    "progreso": min(1.0, sum(b.shape[1] for b in self.grab["buf"]) / self.grab["n"])},
                "umbral": [c.umbral for c in self.canales],
                "calibrando": self.cal is not None,
                "csv": self.csv is not None,
                "simulado": self.simulado,
                "sim_mov": self.sim_sensor.gen.mov if self.sim_sensor else None,
                "log": list(self.log)[:15],
            }

    # ------------------------------------------------------------ datos del sensor
    def procesar_trama(self, seq, adc, sat, usa_rq):
        with self.lock:
            s = self.sensor
            if self._ult_seq is not None and 0 < seq - self._ult_seq - 1 < 10000:
                s["perdidas"] += seq - self._ult_seq - 1
            self._ult_seq = seq
            s["tramas"] += 1
            s["rq"] = usa_rq
            s["saturadas"] += sat
            n, t = self._cnt
            n += adc.shape[1]
            if time.time() - t >= 2:
                s["fs"] = round(n / (time.time() - t), 1)
                n, t = 0, time.time()
            self._cnt = (n, t)

            t0 = self.n_total / P.FS
            self.n_total += adc.shape[1]
            mv = adc * F.MV_POR_CUENTA
            filt, env = np.zeros_like(mv), np.zeros_like(mv)
            for ch, canal in enumerate(self.canales):
                filt[ch], env[ch] = canal.filtrar(mv[ch])

            # grabación de ejemplos para entrenar
            if self.grab:
                self.grab["buf"].append(filt.copy())
                if sum(b.shape[1] for b in self.grab["buf"]) >= self.grab["n"]:
                    senal = np.concatenate(self.grab["buf"], axis=1)[:, DESCARTE_INICIO:self.grab["n"]]
                    k = self.grab["clase"]
                    self.grabaciones.append({"id": self.sig_id, "clase": k, "senal": senal,
                                             "hora": datetime.now().strftime("%H:%M:%S")})
                    self.sig_id += 1
                    self.grab = None
                    self.registrar(f"Grabación guardada: {self.clases[k]['nombre']}")
                    self.guardar_dataset()

            # calibración del reposo (modo umbrales)
            if self.cal is not None:
                for ch in range(2):
                    self.cal[ch].extend(env[ch].tolist())
                if time.time() >= self.cal_fin:
                    for ch, canal in enumerate(self.canales):
                        canal.calibrar(self.cal[ch][F.N_RMS:])
                    self.cal = None
                    self.registrar("Umbrales calibrados")
            elif self.modo == "umbrales":
                for ch, canal in enumerate(self.canales):
                    for _, tipo in canal.detectar(env[ch], t0):
                        acc = B.TABLA_VI.get((ch, tipo))
                        self.brazo.accion_puntual(acc)
                        self.registrar(f"Canal {ch + 1} {tipo} → {B.ACCIONES[acc][0]}")

            # clasificador: una ventana de 200 ms cada 50 ms
            sig = np.concatenate([self.hist, filt], axis=1)
            self.hist = sig[:, -(C.N_VENTANA - 1):]
            probs = None
            if self.modelo is not None:
                X = C.ventanas(sig, C.PASO)
                pr = self.modelo.predecir_proba(X)
                for p in pr:
                    self.probs_hist.append(p)
                probs = np.mean(self.probs_hist, axis=0)
                k = int(np.argmax(probs))
                conf = float(probs[k])
                ok = conf >= UMBRAL_CONFIANZA and k < len(self.clases)
                self.pred = {"clase": k if ok else None, "conf": round(conf, 3),
                             "probs": [round(float(v), 3) for v in probs]}
                if self.modo == "clasificador":
                    accion = self.clases[k]["accion"] if ok else "quieto"
                    if ok and k != self.clase_estable:
                        # acciones "de una vez" (alternar pinza, ir a una estación) solo al empezar el movimiento
                        if B.ACCIONES.get(accion, ("", None, 0))[1] in ("alternar", "pose"):
                            self.brazo.accion_puntual(accion)
                        self.registrar(f"Clase: {self.clases[k]['nombre']} ({conf:.0%})")
                    self.brazo.accion = accion
                if ok:
                    self.clase_estable = k
            else:
                self.pred = None
                if self.modo == "clasificador":
                    self.brazo.accion = "quieto"
            if self.modo != "clasificador" and self.modo != "manual":
                self.brazo.accion = "quieto"

            if self.csv:
                w = self.csv[1]
                cl = "" if not self.pred or self.pred["clase"] is None else self.pred["clase"]
                for i in range(adc.shape[1]):
                    w.writerow([f"{t0 + i / P.FS:.3f}", f"{mv[0, i]:.1f}", f"{mv[1, i]:.1f}",
                                f"{filt[0, i]:.2f}", f"{filt[1, i]:.2f}",
                                f"{env[0, i]:.2f}", f"{env[1, i]:.2f}", cl])

            msg = {"tipo": "senal", "n": self.n_total,
                   "crudo": np.round(mv, 1).tolist(),
                   "filt": np.round(filt, 1).tolist(),
                   "env": np.round(env[:, ::10], 1).tolist(),
                   "rms": [round(float(env[0, -1]), 1), round(float(env[1, -1]), 1)],
                   "pred": self.pred}
        self.publicar(msg)

    # ------------------------------------------------------------ comandos de la página
    def api(self, d):
        acc = d.get("accion")
        with self.lock:
            if acc == "modo":
                self.modo = d["valor"]
                self.brazo.accion = "quieto"
                self.registrar(f"Modo: {self.modo}")
            elif acc == "mover":                      # botones manuales (mantener presionado)
                if self.modo == "manual":
                    self.brazo.accion = d["valor"]
            elif acc == "pose":
                self.brazo.pose(d["valor"])
            elif acc == "puntual":
                self.brazo.accion_puntual(d["valor"])
            elif acc == "calibrar":
                self.cal = [[], []]
                self.cal_fin = time.time() + T_CAL
            elif acc == "csv":
                self.grabar_csv(bool(d["valor"]))
            elif acc == "sim_mov" and self.sim_sensor:
                self.sim_sensor.gen.elegir(int(d["valor"]))
            elif acc == "grabar_clase":
                if self.n_total == 0:
                    return {"ok": False, "error": "No llegan datos del sensor"}
                self.grab = {"clase": int(d["clase"]), "buf": [],
                             "n": int(float(d.get("segundos", 5)) * P.FS) + DESCARTE_INICIO}
            elif acc == "cancelar_grabacion":
                self.grab = None
            elif acc == "borrar_grabacion":
                self.grabaciones = [g for g in self.grabaciones if g["id"] != int(d["id"])]
                self.guardar_dataset()
            elif acc == "nueva_clase":
                self.clases.append({"nombre": d["nombre"][:40] or "Clase", "accion": d.get("accion", "quieto"),
                                    "ayuda": str(d.get("ayuda", ""))[:120]})
                self.guardar_dataset()
            elif acc == "editar_clase":
                c = self.clases[int(d["clase"])]
                if "nombre" in d:
                    c["nombre"] = d["nombre"][:40]
                if d.get("accion") in B.ACCIONES:
                    c["accion"] = d["accion"]
                self.guardar_dataset()
                if self.modelo_info:
                    self.modelo_info["clases"] = [x["nombre"] for x in self.clases]
            elif acc == "borrar_clase":
                k = int(d["clase"])
                self.clases.pop(k)
                self.grabaciones = [dict(g, clase=g["clase"] - (g["clase"] > k))
                                    for g in self.grabaciones if g["clase"] != k]
                self.modelo, self.modelo_info, self.pred = None, None, None
                self.probs_hist.clear()
                self.guardar_dataset()
                self.guardar_modelo()
            elif acc == "entrenar":
                if self.entrenando:
                    return {"ok": False, "error": "Ya se está entrenando"}
                tipo = d.get("modelo", "lda")
                grabs = [dict(g) for g in self.grabaciones]
                n_clases = len(self.clases)
                presentes = {g["clase"] for g in grabs}
                if len(presentes) < 2:
                    return {"ok": False, "error": "Graba al menos 2 movimientos distintos"}
                self.entrenando = {"modelo": tipo, "epoca": 0, "epocas": 1}
                threading.Thread(target=self._entrenar, args=(tipo, grabs, n_clases),
                                 daemon=True).start()
            elif acc in ("elegir_usuario", "nuevo_usuario"):
                if self.entrenando:
                    return {"ok": False, "error": "Espera a que termine el entrenamiento"}
                nombre = str(d.get("nombre", "")).strip()[:30]
                if not nombre:
                    return {"ok": False, "error": "Escribe un nombre"}
                existentes = {carpeta_de(u): u for u in listar_usuarios()}
                if acc == "nuevo_usuario" and carpeta_de(nombre) in existentes:
                    nombre = existentes[carpeta_de(nombre)]     # ya existía: solo se elige
                self.elegir_usuario(nombre)
                if self.modo == "clasificador":
                    self.brazo.accion = "quieto"
                self.registrar(f"Usuario: {nombre}")
            elif acc == "borrar_usuario":
                nombre = str(d.get("nombre", ""))
                otros = [u for u in listar_usuarios() if u != nombre]
                if not otros:
                    return {"ok": False, "error": "Es el único usuario"}
                if self.entrenando:
                    return {"ok": False, "error": "Espera a que termine el entrenamiento"}
                if nombre == self.usuario:
                    self.elegir_usuario(otros[0])
                ruta = os.path.join(CARPETA_USUARIOS, carpeta_de(nombre))
                if os.path.isdir(ruta) and nombre in listar_usuarios():
                    shutil.rmtree(ruta)
                    self.registrar(f"Usuario borrado: {nombre}")
            elif acc == "home":
                self.enviar_brazo("H\n")
                self.brazo.objetivo[:] = B.POSES["inicio"]
                self.brazo.sim[:] = B.POSES["inicio"]
            else:
                return {"ok": False, "error": "acción desconocida"}
        return {"ok": True}

    def _entrenar(self, tipo, grabs, n_clases):
        def progreso(ep, total, info):
            with self.lock:
                self.entrenando = {"modelo": tipo, "epoca": ep, "epocas": total, "info": info}
            self.publicar({"tipo": "entreno", **self.entrenando})
        try:
            modelo, res = C.entrenar(tipo, grabs, n_clases, progreso)
            with self.lock:
                self.modelo = modelo
                self.modelo_info = dict(res, tipo=tipo, clases=[c["nombre"] for c in self.clases],
                                        fecha=datetime.now().strftime("%Y-%m-%d %H:%M"))
                self.probs_hist.clear()
                self.guardar_modelo()
                acc = res["exactitud"]
                self.registrar(f"Modelo {tipo.upper()} entrenado: exactitud "
                               + ("—" if acc is None else f"{acc:.0%}"))
        except Exception as e:     # se muestra en la página
            self.registrar(f"Error al entrenar: {e}")
        finally:
            with self.lock:
                self.entrenando = None

    def grabar_csv(self, on):
        if on and not self.csv:
            os.makedirs(CARPETA_SESIONES, exist_ok=True)
            base = os.path.join(CARPETA_SESIONES, datetime.now().strftime("sesion_%Y%m%d_%H%M%S"))
            fm = open(base + "_muestras.csv", "w", newline="", encoding="utf-8")
            fe = open(base + "_eventos.csv", "w", newline="", encoding="utf-8")
            wm, we = csv.writer(fm), csv.writer(fe)
            wm.writerow(["t", "c1_mV", "c2_mV", "f1", "f2", "env1", "env2", "clase"])
            we.writerow(["t", "evento"])
            self.csv = (fm, wm, fe, we)
            self.registrar("Grabando CSV en sesiones/")
        elif not on and self.csv:
            self.csv[0].close()
            self.csv[2].close()
            self.csv = None
            self.registrar("CSV guardado")

    # ------------------------------------------------------------ brazo
    def enviar_brazo(self, texto):
        s = self.arm_sock
        if s:
            try:
                s.sendall(texto.encode())
            except OSError:
                pass

    def bucle_brazo(self):
        """20 veces por segundo: mueve el brazo según la acción y lo envía."""
        t_ant, t_env, ultimo = time.time(), 0, None
        n = 0
        while True:
            time.sleep(0.05)
            ahora = time.time()
            with self.lock:
                self.brazo.paso(ahora - t_ant)
                obj = tuple(np.round(self.brazo.objetivo, 1))
                est = self.brazo.estado()
            t_ant = ahora
            if self.arm_sock and (obj != ultimo or ahora - t_env > 0.5):
                self.enviar_brazo("M " + " ".join(f"{v:.1f}" for v in obj) + "\n")
                ultimo, t_env = obj, ahora
            self.publicar({"tipo": "brazo", **est})
            n += 1
            if n % 10 == 0:
                self.publicar(self.estado())


# ---------------------------------------------------------------- servidores TCP / UDP
def recibir(sock, n):
    datos = b""
    while len(datos) < n:
        parte = sock.recv(n - len(datos))
        if not parte:
            raise ConnectionError("cerrado")
        datos += parte
    return datos


def atender_sensor(sis, conn, ip):
    conn.settimeout(5)
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    with sis.lock:
        sis.sensor.update(conectado=True, ip=ip)
        sis._ult_seq = None
        sis.registrar(f"ESP32 de sensores conectado ({ip})")
    try:
        previo = b""
        while True:
            # buscar la marca 'E' + 'M'/'R' (si se perdió un byte, se resincroniza)
            b = previo or recibir(conn, 1)
            previo = b""
            if b != b"E":
                continue
            m = recibir(conn, 1)
            tam = P.tam_trama(b"E" + m)
            if tam is None:
                previo = m if m == b"E" else b""
                continue
            trama = b"E" + m + recibir(conn, tam - 2)
            try:
                seq, _, adc, sat, usa_rq = P.desempaquetar(trama)
            except ValueError:
                continue
            sis.procesar_trama(seq, adc, sat, usa_rq)
    except (OSError, ConnectionError):
        pass
    finally:
        conn.close()
        with sis.lock:
            sis.sensor["conectado"] = False
            sis.registrar("ESP32 de sensores desconectado")


def atender_brazo(sis, conn, ip):
    conn.settimeout(None)
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    with sis.lock:
        if sis.arm_sock:
            try:
                sis.arm_sock.close()
            except OSError:
                pass
        sis.arm_sock, sis.arm_ip = conn, ip
        sis.registrar(f"ESP32 del brazo conectado ({ip})")
    buf = b""
    try:
        while True:
            datos = conn.recv(256)
            if not datos:
                break
            buf += datos
            *lineas, buf = buf.split(b"\n")
            for l in lineas:
                p = l.decode(errors="ignore").split()
                if len(p) == 5 and p[0] == "P":
                    try:
                        with sis.lock:
                            sis.brazo.real = np.array([float(v) for v in p[1:]])
                    except ValueError:
                        pass
    except OSError:
        pass
    finally:
        with sis.lock:
            if sis.arm_sock is conn:
                sis.arm_sock, sis.arm_ip, sis.brazo.real = None, None, None
                sis.registrar("ESP32 del brazo desconectado")
        conn.close()


def abrir_tcp(puerto):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        srv.bind(("0.0.0.0", puerto))
    except OSError:
        raise SystemExit(f"El puerto {puerto} está ocupado: ¿ya hay otro servidor abierto? "
                         "Ciérralo (Ctrl+C en su terminal) y vuelve a intentar.")
    srv.listen(2)
    return srv


def servidor_tcp(sis, srv, atender):
    while True:
        conn, (ip, _) = srv.accept()
        threading.Thread(target=atender, args=(sis, conn, ip), daemon=True).start()


def faro_udp():
    """Avisa por broadcast dónde está el servidor, para que los ESP32 lo encuentren solos."""
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    msg = f"EMGSRV {P.PUERTO_SENSORES} {P.PUERTO_BRAZO}".encode()
    while True:
        destinos = {"255.255.255.255"} | {ip.rsplit(".", 1)[0] + ".255" for ip in ips_locales()}
        for d in destinos:
            try:
                u.sendto(msg, (d, P.PUERTO_DESCUBRIR))
            except OSError:
                pass
        time.sleep(1)


# ---------------------------------------------------------------- servidor web
TIPOS = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}


def crear_handler(sis):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def responder(self, cuerpo, tipo="application/json", codigo=200):
            datos = cuerpo.encode() if isinstance(cuerpo, str) else cuerpo
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(datos)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(datos)

        def do_GET(self):
            ruta = urlparse(self.path).path
            if ruta == "/stream":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                cola = queue.Queue(maxsize=300)
                cola.put("data: " + json.dumps(sis.estado()) + "\n\n")
                sis.clientes.append(cola)
                try:
                    while True:
                        self.wfile.write(cola.get().encode())
                        self.wfile.flush()
                except OSError:
                    pass
                finally:
                    sis.clientes.remove(cola)
                return
            if ruta == "/api/info":
                f, h = F.respuesta_filtro()
                info = {"acciones": {k: v[0] for k, v in B.ACCIONES.items()},
                        "articulaciones": B.ARTICULACIONES,
                        "lim_min": B.LIM_MIN.tolist(), "lim_max": B.LIM_MAX.tolist(),
                        "filtro": {"f": f, "db": h, "notch": F.F_NOTCH, "banda": F.BANDA},
                        "sim_movs": [m[0] for m in SIM.MOVIMIENTOS],
                        "ips": ips_locales(), "puerto": self.server.server_port}
                self.responder(json.dumps(info))
                return
            if ruta == "/":
                ruta = "/index.html"
            archivo = os.path.normpath(os.path.join(CARPETA_WEB, ruta.lstrip("/")))
            if not archivo.startswith(CARPETA_WEB) or not os.path.isfile(archivo):
                self.send_error(404)
                return
            with open(archivo, "rb") as f:
                self.responder(f.read(), TIPOS.get(os.path.splitext(archivo)[1], "application/octet-stream"))

        def do_POST(self):
            if urlparse(self.path).path != "/api":
                self.send_error(404)
                return
            try:
                n = int(self.headers.get("Content-Length", 0))
                d = json.loads(self.rfile.read(n) or b"{}")
                r = sis.api(d)
            except (ValueError, KeyError, IndexError, TypeError) as e:
                r = {"ok": False, "error": str(e)}
            self.responder(json.dumps(r))
    return Handler


def main():
    ap = argparse.ArgumentParser(description="Servidor del brazo EMG por WiFi")
    ap.add_argument("--simular", action="store_true", help="simula los sensores y el brazo")
    ap.add_argument("--sin-brazo-simulado", action="store_true",
                    help="con --simular, no simula el ESP32 del brazo")
    a = ap.parse_args()

    srv_sensores, srv_brazo = abrir_tcp(P.PUERTO_SENSORES), abrir_tcp(P.PUERTO_BRAZO)
    sis = Sistema(simulado=a.simular)
    for srv_tcp, atender in ((srv_sensores, atender_sensor), (srv_brazo, atender_brazo)):
        threading.Thread(target=servidor_tcp, args=(sis, srv_tcp, atender), daemon=True).start()
    threading.Thread(target=faro_udp, daemon=True).start()
    threading.Thread(target=sis.bucle_brazo, daemon=True).start()

    if a.simular:
        sis.sim_sensor = SIM.SensorSimulado("127.0.0.1")
        sis.sim_sensor.start()
        if not a.sin_brazo_simulado:
            SIM.BrazoSimulado("127.0.0.1").start()

    srv = None
    for puerto in PUERTOS_WEB:
        try:
            srv = ThreadingHTTPServer(("0.0.0.0", puerto), crear_handler(sis))
            break
        except OSError:
            print(f"Puerto {puerto} ocupado o bloqueado, probando otro...")
    if srv is None:
        raise SystemExit("No se pudo abrir ningún puerto web.")
    srv.daemon_threads = True
    print("\n  Servidor del brazo EMG listo")
    print(f"  Sensores: TCP {P.PUERTO_SENSORES} | Brazo: TCP {P.PUERTO_BRAZO} | Aviso UDP {P.PUERTO_DESCUBRIR}")
    print(f"  Página:   http://localhost:{puerto}")
    for ip in ips_locales():
        print(f"            http://{ip}:{puerto}   (desde el celular u otra PC de la misma red)")
    print("  Ctrl+C para salir\n")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        sis.grabar_csv(False)


if __name__ == "__main__":
    main()
