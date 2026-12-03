# Adquisición EMG – avance 1

1. Cargar `esp32_emg/esp32_emg.ino` en el ESP32 (Arduino IDE, placa "ESP32 Dev Module").
   - MyoWare 2.0: alimentar a 3.3 V, salida RAW → GPIO34 (canal 1) y GPIO35 (canal 2), GND común.
   - Electrodos: dos sobre el vientre del músculo (p. ej. flexores del antebrazo), alineados con las fibras; el de referencia sobre hueso (codo).
   - Con electrodos puestos, usar laptop **desconectada del cargador** o batería.
2. `pip install pyserial numpy scipy matplotlib`
3. Grabar: `python captura.py --puerto COM5 --segundos 10 --etiqueta reposo` y otra con `--etiqueta puno_cerrado` (alternar 2 s de reposo y 2 s de contracción).
4. Analizar: `python analisis.py emg_puno_cerrado_....csv` → figuras en `figuras/` (tiempo, espectro antes/después, respuesta de los filtros) e imprime RMS, MAV, WL, ZC y frecuencia mediana.
   Sin hardware todavía: `python analisis.py --demo`.

Si `fs efectiva` sale bastante menor a 1000 Hz, revisar que el monitor serie del IDE esté cerrado y que los baudios sean 921600.
