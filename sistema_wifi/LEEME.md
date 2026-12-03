# Brazo EMG por WiFi: ESP32 + servidor (laptop o Raspberry Pi) + página web

```
MyoWare 1 y 2 ─► ESP32 de sensores ──WiFi, TCP 5000──►  SERVIDOR (laptop Windows   ──WiFi, TCP 5001──► ESP32 del brazo ─► 4 A4988 ─► 4 motores PaP
  (RAW)          1 kHz, bloques 200 ms, RQ              o Raspberry Pi, Python)
                                                              │ HTTP 8080
                                                              ▼
                                         Página web (laptop, celular o tablet en la misma red)
```

## Carpetas

| Carpeta / archivo | Qué es |
|---|---|
| `esp32_sensores/esp32_sensores.ino` | Firmware del ESP32 que lee los 2 MyoWare (GPIO34 y 35) a 1 kHz con timer, hace la RQ y envía una trama cada 200 ms por socket TCP |
| `esp32_brazo/esp32_brazo.ino` | Firmware del ESP32 del brazo: recibe los ángulos y mueve 4 motores paso a paso con rampa de aceleración |
| `servidor/servidor.py` | El servidor. Se ejecuta este archivo |
| `servidor/protocolo.py` | Formato de las tramas, RQ y RQ⁻¹ |
| `servidor/filtros.py` | Filtro de interferencia (notch 60/180 Hz + pasabanda 20–450 Hz), envolvente RMS y detector por umbrales |
| `servidor/clasificador.py` | Clasificadores: LDA con características y CNN 1D (solo numpy) |
| `servidor/brazo.py` | Articulaciones, límites, poses y acciones del brazo |
| `servidor/simulador.py` | Simula el ESP32 de sensores y el del brazo (para probar sin hardware) |
| `servidor/web/` | La página (HTML, CSS, JS y three.js incluido; funciona sin internet) |

## 1. Probar sin hardware (5 minutos)

```bash
cd servidor
pip install -r requirements.txt
python servidor.py --simular
```
Abre la dirección que aparece (por ejemplo `http://localhost:8080`). Si el puerto 8080 está
bloqueado en Windows, el servidor prueba solo el 8765, 5050 y 8000.

Prueba del clasificador con el simulador:
1. Ve a **Entrenar**, crea un usuario de prueba y, abajo a la derecha, elige el movimiento que hace la "mano simulada".
2. Para cada movimiento: elígelo en el simulador y pulsa **● Grabar** en la fila del mismo nombre.
   Graba cada uno 2 o 3 veces.
3. Elige **LDA** o **CNN 1D** y pulsa **Entrenar modelo**. Sale la exactitud y la matriz de confusión.
4. Cambia el movimiento simulado: la predicción en vivo cambia y el brazo 3D se mueve.

## 2. Con el hardware real

### Red WiFi
Todos los equipos (los 2 ESP32 y la laptop o la Raspberry Pi) deben estar en la **misma red de
2,4 GHz**. Por defecto los firmwares usan la red `PDS` con clave `pds12345`: cámbialas en
`SSID` y `CLAVE` de los dos .ino. Puede ser un router o la "Zona con cobertura inalámbrica móvil"
de Windows (configúrala en 2,4 GHz).

No hace falta escribir ninguna IP: el servidor avisa por UDP (puerto 5005) dónde está y los ESP32
lo encuentran solos. Si tu red bloquea ese aviso, pon la IP del servidor en `IP_FIJA` de cada .ino.

### ESP32 de sensores
- MyoWare 1 → GPIO34: cara interna del **antebrazo**, a un tercio del codo hacia la muñeca (**flexores**).
  Se activa al cerrar el puño o doblar la muñeca.
- MyoWare 2 → GPIO35: centro del **bíceps**, a lo largo del músculo. Se activa al doblar el codo.
- El electrodo de referencia de cada placa va sobre hueso o lejos del músculo.
  + → 3V3, − → GND en los dos.
- Placa "ESP32 Dev Module", core Arduino-ESP32 3.x. Cargar `esp32_sensores.ino`.
- El LED azul de la placa se enciende cuando ya está conectado al servidor.
- `USAR_RQ 1` envía con recuantización (6 bits, como pidió el profesor); `0` envía 12 bits completos.
- **Seguridad:** con electrodos puestos, alimenta el ESP32 y los MyoWare solo con batería.

### ESP32 del brazo
- Conexiones en el encabezado del .ino (STEP/DIR por motor, EN común en GPIO23, A4988 a 1/16 de paso, 12 V).
- Ajusta `RELACION` (vueltas del motor por vuelta de cada articulación), `LIM_MIN/LIM_MAX` e
  `INVERTIR` según tu brazo. Los límites deben coincidir con `servidor/brazo.py`.
- El brazo es tipo humanoide y cuelga de un soporte de hombro: base = giro del hombro, hombro =
  elevación hacia adelante (0° = colgando), codo = flexión (0° = estirado), pinza = mano (0° abierta).
- **Antes de encenderlo, deja el brazo colgando recto con la mano abierta** (pose de inicio, todo en
  0°): no hay finales de carrera, así que esa es su referencia.
- Si pierde la comunicación más de 2,5 s, el brazo se detiene donde está.
- Sin WiFi se puede probar desde el Monitor Serie (115200): `M 0 30 60 0`, `E 0`, `H`.

### Servidor
**Laptop con Windows**
```bat
cd servidor
pip install -r requirements.txt
python servidor.py
```
La primera vez Windows pregunta por el Firewall: permite Python en **redes privadas** (si no, los
ESP32 y el celular no pueden conectarse). La red WiFi debe estar marcada como "Privada".

**Raspberry Pi** (Raspberry Pi OS)
```bash
sudo apt install python3-numpy python3-scipy
cd servidor
python3 servidor.py
```

Abre la página en la misma laptop/Raspberry (`http://localhost:8080`) o desde el celular con la
dirección `http://<IP>:8080` que muestra la terminal (también está en la pestaña **Conexiones**).

## 3. Uso de la página

- **Monitor**: las 2 señales en vivo (filtrada con su envolvente RMS, o cruda), el brazo en 3D
  (se puede girar con el mouse), los ángulos de las 4 articulaciones y el movimiento detectado.
  Modos de control:
  - *Clasificador*: el brazo hace la acción del movimiento reconocido mientras lo mantienes.
  - *Umbrales*: el método de la Tabla VI (breve/sostenida por canal). Primero **Calibrar reposo**.
  - *Manual*: botones (mantener presionado).
  **● Grabar CSV** guarda `sesiones/sesion_..._muestras.csv` (t, señal cruda y filtrada, envolvente, clase) y `_eventos.csv`.
- **Entrenar**: lista de movimientos (puedes renombrarlos, agregar otros y elegir qué acción del
  brazo hace cada uno), grabación con cuenta regresiva, entrenamiento y predicción en vivo.
  **Usuarios:** arriba en Entrenar eliges quién está entrenando o creas uno nuevo. Cada persona
  tiene sus propios movimientos, grabaciones y modelo en `servidor/datos/usuarios/<nombre>/`
  (clases.json, dataset.npz, modelo.npz y modelo.json). Todo se guarda al momento y al reiniciar el
  servidor se abre el último usuario usado con su modelo ya cargado. Los datos que se grabaron con la
  versión anterior (sin usuarios) pasan solos al usuario «Maxlr».
- **Filtro**: espectro en vivo (crudo vs. filtrado, se ve desaparecer el pico de 60 Hz) y la
  respuesta en frecuencia del filtro.
- **Conexiones**: estado de cada ESP32, tramas perdidas, frecuencia de muestreo medida.

### Consejos para grabar con los sensores reales
- Electrodos en el mismo lugar cada día; si los mueves, vuelve a grabar y entrenar.
- Graba cada movimiento 3 o 4 veces de 5 s (unos 15–20 s por movimiento), relajando entre una y otra.
- Haz la misma fuerza al grabar y al usarlo. Incluye siempre «Reposo».
- Con un sensor en los flexores y otro en el bíceps, los movimientos que mejor se separan son los
  de la lista por defecto: **Reposo** (nada activo), **Cerrar puño** (solo flexores), **Doblar el codo**
  (solo bíceps) y **Puño + codo** (los dos). Movimientos que usan músculos sin sensor (abrir la
  mano, extender la muñeca) se confunden con Reposo.
- La acción «Abrir/cerrar pinza (alterna)» cambia la pinza una vez cada vez que empieza el movimiento,
  así con un solo movimiento se abre y se cierra.
- La exactitud se mide con el último 25 % de cada grabación, que el modelo no vio al entrenar.

## 4. Qué clasificador usar y por qué

Con **solo 2 sensores** se recomienda el **LDA con características** (opción por defecto):
de cada ventana de 200 ms y cada canal se calculan 5 números clásicos del EMG
(MAV y RMS = fuerza; longitud de onda, cruces por cero y cambios de pendiente = "forma" y
frecuencia). El LDA aprende el promedio de esos números para cada movimiento. Entrena al instante,
necesita pocos datos y es fácil de explicar.

La **CNN 1D** (2 capas convolucionales, ~900 parámetros, escrita con numpy para no instalar
TensorFlow en la Raspberry Pi) aprende sola los patrones a partir de la señal filtrada. Necesita
más ejemplos y tarda más en entrenar (unos segundos en la laptop, más en la Raspberry Pi). Sirve
como comparación en el informe: LDA vs. CNN vs. umbrales.

En los dos casos se predice cada 50 ms y se promedian las últimas 4 predicciones (200 ms); si la
seguridad es menor al 60 % el brazo se queda quieto.

## 5. Qué se verificó y qué falta

- Con el simulador, de punta a punta por sockets TCP reales (RQ → RQ⁻¹ → filtro → clasificador →
  brazo simulado por TCP): 10 grabaciones de 4 s, LDA 100 % y CNN 100 % de exactitud en datos de
  prueba (los datos simulados son mucho más fáciles que los reales). Página probada en Chromium
  (escritorio y celular) sin errores.
- Perfiles probados (2026-12-02): tus datos reales del 1/12 (11 grabaciones, LDA 84 %) se migraron
  al usuario «Maxlr» y se cargan bien; se creó otro usuario, se entrenó aparte y al cambiar de uno a
  otro se carga el modelo de cada uno.
- La rampa y la generación de pasos del firmware del brazo se probaron compilando esa parte en PC.
- Los dos .ino **no se compilaron para ESP32** (no había Arduino IDE disponible aquí):
  compilarlos y cargarlos es el primer paso pendiente.
- Falta probar con los MyoWare y el brazo reales y ajustar `RELACION` y los límites.
