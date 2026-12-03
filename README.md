# Brazo robótico asistente controlado por EMG

Trabajo final del curso **Procesamiento Digital de Señales (PDS)**, UPC, ciclo 2026-20.

Un brazo robótico de 4 motores paso a paso se controla con la actividad muscular del usuario.
Dos sensores **MyoWare 2.0** (flexores del antebrazo y bíceps) se leen con un **ESP32** a 1 kHz;
la señal viaja por **WiFi** a un servidor en Python (laptop o Raspberry Pi) que la filtra,
la clasifica y envía los ángulos a un segundo ESP32 que mueve el brazo. Todo se ve y se maneja
desde una página web (gráficas en vivo, brazo 3D y entrenamiento del clasificador).

```
MyoWare x2 ─► ESP32 sensores ──WiFi TCP 5000──► Servidor Python ──WiFi TCP 5001──► ESP32 brazo ─► 4 A4988 ─► 4 motores PaP
                                                     │ HTTP 8080
                                                     ▼
                                         Página web (PC, celular o tablet)
```

## Procesamiento de la señal

| Etapa | Qué se hace |
|---|---|
| Adquisición | 2 canales a 1 kHz con timer del ESP32, bloques de 200 ms |
| Recuantización | RQ en el ESP32 para reducir la trama y RQ⁻¹ en el servidor |
| Filtro de interferencia | Notch 60 Hz y 180 Hz + Butterworth pasabanda 20–450 Hz |
| Características | Envolvente RMS y características de Hudgins (MAV, RMS, WL, ZC, SSC) en ventanas de 200 ms |
| Clasificación | LDA (por defecto) y una CNN 1D pequeña como comparación |
| Control | Cada clase se traduce en un movimiento del brazo (pinza, subir, bajar, reposo) |

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| [`sistema_wifi/`](sistema_wifi/) | **Prototipo final**: servidor Python, página web y firmwares de los dos ESP32. Ver su [LEEME](sistema_wifi/LEEME.md) |
| [`adquisicion/`](adquisicion/) | Primera etapa: captura por USB y análisis en tiempo y frecuencia |
| [`avance_sockets/`](avance_sockets/) | Avance del curso: ESP32 como cliente TCP, RQ/RQ⁻¹, filtros y reportes |
| [`tiempo_real/`](tiempo_real/) | Servidor y web de visualización en tiempo real (versión intermedia) |
| [`matlab/`](matlab/) | Scripts de MATLAB para captura y recuantización |
| [`documentos/`](documentos/) | Informe, propuesta, presentación, guion de exposición, correcciones y figuras |

## Cómo probarlo sin hardware

Requiere Python 3.10 o superior.

```bash
cd sistema_wifi/servidor
pip install -r requirements.txt
python servidor.py --simular
```

Luego abre `http://localhost:8080` en el navegador. El modo `--simular` genera señales EMG
falsas y simula el brazo, así se puede entrenar el clasificador y ver el brazo 3D moverse.

## Cómo usarlo con el hardware

1. Abre `sistema_wifi/esp32_sensores/esp32_sensores.ino` y `sistema_wifi/esp32_brazo/esp32_brazo.ino`
   en Arduino IDE, cambia `SSID` y `CLAVE` por los de tu red WiFi (2,4 GHz) y cárgalos a cada ESP32.
2. Conecta la laptop o Raspberry Pi a la misma red y ejecuta `python servidor.py`.
3. Los ESP32 encuentran el servidor solos (descubrimiento por UDP), no hace falta IP fija.

Los detalles de conexiones, pines y uso de la web están en [`sistema_wifi/LEEME.md`](sistema_wifi/LEEME.md).

## Materiales

- 2 sensores MyoWare 2.0 (salida RAW) y electrodos
- 2 ESP32
- 4 motores paso a paso con drivers A4988
- Laptop o Raspberry Pi con Python
