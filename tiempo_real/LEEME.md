# EMG en tiempo real (página local + modelo de control del brazo)

Así viaja la señal: **MyoWare (RAW) → ESP32 (timer 1 kHz, USB) → laptop (Python) → navegador**

## Archivos
- `servidor_tiempo_real.py`: lee el ESP32, filtra, calcula la envolvente, detecta contracciones, traduce cada una a un comando y sirve la página.
- `web/index.html`: la página, con un plotter por canal, el brazo simulado, la tabla de comandos y el historial.

## Cómo correrlo
1. `pip install numpy scipy pyserial`
2. En el ESP32 va el mismo sketch del paso 2 (timer a 1 kHz, `c1,c2` por línea, 921600 baudios). Cierra el Plotter serie de Arduino.
3. `python servidor_tiempo_real.py COM3` (pon tu puerto). Para probar sin sensor usa `python servidor_tiempo_real.py --simular`.
4. Abre `http://localhost:8080`.
5. Relaja el brazo y pulsa **Calibrar reposo (3 s)**.
6. Si solo tienes un sensor puesto, marca **Modo 1 canal**.

## Qué hace con cada bloque de 50 ms
1. **Filtro**: notch de 60 Hz (quita la red eléctrica) + pasabanda Butterworth de 20–450 Hz, orden 4. Se aplica en tiempo real y guarda su estado entre bloques.
2. **Envolvente RMS** con ventana de 200 ms, que mide qué tan fuerte está la contracción.
3. **Umbral**: en reposo se mide la envolvente y se calcula umbral = mediana + 5·desviación (y como mínimo 3 veces el reposo). También puedes escribirlo a mano.
4. **Detector**: si la envolvente pasa el umbral y la contracción dura menos de 0,8 s es **breve**; si dura más, es **sostenida**. Lo que dura menos de 80 ms se ignora, y después de cada contracción hay 0,3 s de tiempo muerto.
5. **Comando** (Tabla VI):

| Señal | Breve | Sostenida |
|---|---|---|
| Canal 1 | Cerrar pinza | Abrir pinza |
| Canal 2 | Subir | Bajar |

En el modo 1 canal, una contracción breve alterna la pinza y una sostenida alterna la posición.

6. **Brazo simulado**: tiene 2 estaciones (abajo y arriba) y la pinza (abierta o cerrada). Más adelante cada comando se convierte en pasos para los motores PaP.

## Grabar
El botón **Grabar CSV** guarda dos archivos en la carpeta desde donde corres el script: `sesion_..._muestras.csv` (t, c1, c2, env1, env2) y `sesion_..._eventos.csv` (los comandos). Sirven para las gráficas y tablas del informe.

## Parámetros que puedes ajustar (arriba del .py)
`T_SOST` (0,8 s), `K_CAL` (5), `FACTOR_MIN` (3), `N_RMS` (200 muestras), `T_REFRAC` (0,3 s).
