# Avance: ESP32 → WiFi «PDS» → Raspberry Pi (sockets TCP)

Implementa las indicaciones de la pizarra: sensores → ESP32 con WiFi → red «PDS» (TCP/IP,
sockets cliente-servidor) → Raspberry Pi que guarda CSV, aplica RQ⁻¹, analiza interferencia,
distorsión y ruido, filtra, predice, muestra en pantalla, sirve una página web e imprime reportes.

## Archivos

| Archivo | Qué hace |
|---|---|
| `esp32_cliente_tcp/esp32_cliente_tcp.ino` | ESP32: muestrea 2 canales a 1 kHz (GPIO34 y 35), aplica RQ (6 bits + factor por bloque de 200 ms) y envía una trama de 420 bytes cada 200 ms al servidor |
| `raspberry/servidor_emg.py` | Raspberry Pi: servidor de sockets (puerto 5000), RQ⁻¹, CSV, filtro, umbrales, predicción, tabla en pantalla y servidor web (puerto 8080) |
| `raspberry/protocolo.py` | Formato de la trama, RQ y RQ⁻¹ (igual que `recuantizacion_emg.m`) |
| `raspberry/procesamiento.py` | Filtro seleccionado (notch 60 y 180 Hz + Butterworth 20–450 Hz en SOS), envolvente RMS, umbrales, indicadores de ruido, predictor AR y señal de prueba |
| `raspberry/reporte.py` | Reporte PDF imprimible de una sesión (tablas y curvas) |
| `raspberry/analisis_avance.py` | Figuras y tablas del documento: SNR de la RQ, comparación de filtros, predicción |
| `raspberry/simulador_esp32.py` | Hace de ESP32 por software para probar todo sin hardware |
| `raspberry/web/index.html` | Página que se ve en el celular o la laptop |
| `raspberry/ejemplo_sesion_simulada/` | CSV y reporte de la prueba con señal simulada |

## Cómo probar sin hardware (en la Raspberry Pi o en una PC)

```bash
pip install numpy scipy matplotlib
cd raspberry
python3 servidor_emg.py                      # terminal 1: queda esperando
python3 simulador_esp32.py 127.0.0.1         # terminal 2: envía 30 s de EMG simulado
```
Abrir `http://localhost:8080` en el navegador. Los CSV quedan en `raspberry/sesiones/`.

## Con el ESP32 real

1. Crear la red WiFi **PDS** (router o punto de acceso) y darle a la Raspberry Pi la IP fija
   `192.168.4.10` (o cambiar `IP_RPI` en el .ino).
2. En el .ino poner la clave real de la red en `CLAVE`. Placa: ESP32 Dev Module, core 3.x
   (el mismo que usa `PRUEBA1PDS_corregido.ino`).
3. En la Raspberry Pi: `python3 servidor_emg.py`. Encender el ESP32; en la pantalla aparece su IP.
4. Mantener el brazo en reposo los primeros 5 s (calibración de umbrales).
5. Desde el celular conectado a «PDS»: `http://192.168.4.10:8080`. El botón de la página descarga
   el reporte PDF. También: `python3 reporte.py sesiones/<sesion>_muestras.csv`.
6. Para las figuras del documento con datos reales:
   `python3 analisis_avance.py sesiones/<sesion>_muestras.csv`.

SEGURIDAD: con electrodos puestos, alimentar el ESP32 y los MyoWare solo con batería.

## Qué se verificó y qué falta

- Prueba de extremo a extremo con el simulador: 149 de 150 bloques recibidos (1 % de pérdida
  simulada a propósito), 7 de 7 comandos detectados, web y reporte funcionando.
- La RQ del .ino se compiló como C++ en PC y dio exactamente los mismos bytes que `protocolo.py`
  en 300 bloques. El .ino completo **no** se compiló para ESP32 (no había Arduino IDE disponible):
  compilarlo y cargarlo es el primer paso pendiente.
- Todos los números del documento salen de la señal simulada; hay que repetirlos con capturas reales.
