# Qué hace cada script de MATLAB

## 1. `lab1.m` – Grabar voz y guardarla en un archivo

1. Define los parámetros: `fs = 16000` Hz, `r = 16` bits, 5 s, 1 canal (mono). `factor = 2^15 − 1 = 32767` es el valor máximo de un entero de 16 bits con signo.
2. Espera Enter y graba 5 s del micrófono con `audiorecorder` / `recordblocking`.
3. `getaudiodata(x,'double')` devuelve la señal normalizada entre −1 y 1.
4. Grafica la señal: a la izquierda como curva continua (`plot`) y a la derecha como muestras discretas (`stem`), para ver que es una señal muestreada.
5. Espera Enter y la reproduce con `sound`.
6. Cuantiza: multiplica por `factor` y redondea (pasa de −1..1 a enteros −32767..32767).
7. Guarda esos enteros en `voz2.dat` con `fwrite(...,'int8')`.

**Errores:**
- Se graba y escala a 16 bits, pero se guarda como `int8` (rango −128..127). Todo valor mayor se recorta a ±127 y la voz queda casi como una onda cuadrada (saturación). Solución: guardar con `'int16'`, o usar `r = 8` para que `factor = 127`.
- El mensaje dice "voz.dat" pero el archivo se llama `voz2.dat`.
- `recua_02_20261.m` lee `voz.dat` a 8 kHz con `int8`; este script graba a 16 kHz y 16 bits. Para que encajen, los dos deben usar el mismo `fs`, el mismo `r` y el mismo nombre de archivo.

## 2. `recua_02_20261.m` – Recuantización por bloques (compresión)

Idea: bajar de 8 bits a 4 bits por muestra, pero en bloques, con un factor de escala por bloque para no perder tanta calidad.

1. Parámetros: `fs = 8000`, `r = 8` bits originales, `rp = 4` bits nuevos, `rfe = 6` bits para guardar el factor de escala, 5 s.
2. Lee `voz.dat` como `int8` y lo divide entre 127 para volver al rango −1..1 → `x`.
3. Divide la señal en 5 bloques de `TAM/5 = 8000` muestras (1 s cada uno).
4. **Transmisión (codificación):** en cada bloque
   - `fe(i)` = valor máximo absoluto del bloque (factor de escala).
   - Cada muestra se divide entre `fe(i)` (queda entre −1 y 1) y se multiplica por `2^(rp−1) − 1 = 7` y se redondea → enteros de −7 a 7 (4 bits) → `yp`.
5. **Almacenamiento:** escribe un archivo `voz_recua.dat`.
6. **Recepción (decodificación):** `y = yp · fe(i) / 7`, es decir, el proceso inverso.
7. **Error y SNR:** `error = x − y`; calcula la energía de la señal y del error, y `SNR = 10·log10(E_x / E_error)` en dB. Mayor SNR = mejor calidad.
8. **Factor de compresión:** bits originales / bits nuevos = `(TAM·8) / (5·6 + TAM·4)` ≈ 2 (se ocupa la mitad).
9. Reproduce la señal reconstruida para escuchar la diferencia.

**Errores:**
- **Se guarda el archivo equivocado:** `fwrite(fid,datos,'int8')` guarda los datos originales, no los recuantizados. Debería guardar `yp` (y los factores de escala codificados).
- **`fe_cod` se sobrescribe en cada vuelta** (falta el índice `(i)`) y además la fórmula `fe(i)*31/fe(i)` siempre da 31. Lo correcto sería `fe_cod(i) = round(fe(i)*(2^(rfe-1)-1))`. Y al decodificar habría que usar `fe_cod(i)/31` en vez de `fe(i)`; si no, el SNR no incluye el error de cuantizar el factor de escala.
- `TAM` se fuerza a `fs*duracion = 40000` sin importar el tamaño real del archivo. Si el archivo es más largo (por ejemplo el de `lab1.m`, 16 kHz × 5 s = 80000), `x − y` falla porque los tamaños no coinciden. Conviene recortar: `x = x(1:TAM);`.
- Si un bloque es todo silencio, `fe(i) = 0` y se divide entre cero (NaN). Se puede usar `max(fe(i), eps)`.

## 3. `prueba1.m` – Captura EMG desde el ESP32 por puerto serie

Es el que se relaciona con el proyecto del brazo controlado por EMG: es la etapa de **adquisición de la señal**.

1. Abre el puerto serie (`COM4`, 115200 baudios) donde está conectado el ESP32 y limpia lo que haya en el buffer.
2. Envía la letra `"I"` al ESP32 como orden de "iniciar captura".
3. Lee líneas hasta que el ESP32 responda con el texto `"Inicio de Datos"`.
4. Lee 5000 líneas; cada línea es un número (lectura del ADC del ESP32, 0 a 4095 por ser de 12 bits) y lo convierte a número con `str2double`.
5. Cierra el puerto.
6. Arma un eje de tiempo de 0 a 5 s (5000 muestras en 5 s → supone **fs = 1000 Hz**) y grafica la señal EMG cruda.

**Observaciones:**
- Solo funciona con un firmware del ESP32 que espere la `"I"`, imprima `"Inicio de Datos"` y luego mande **un solo valor por línea**. El sketch que ya tenemos en el proyecto (`pds/emg/adquisicion/esp32_emg/esp32_emg.ino`) es distinto: transmite sin parar, a 921600 baudios, 2 canales y en formato `t_us,ch1_mV,ch2_mV`. Hay que usar uno u otro, o adaptar uno de los dos.
- El eje de tiempo con `linspace(0,5,...)` asume que el ESP32 muestrea exactamente a 1 kHz; si no, la gráfica queda mal escalada. Es mejor que el ESP32 mande también el tiempo, o usar `t = (0:N-1)/fs`.
- Si llega una línea vacía o con texto, `str2double` da `NaN`.
- Siguiente paso natural para el proyecto: quitar el offset (restar la media), aplicar notch 60 Hz y pasa-banda 20–450 Hz, calcular la envolvente RMS y graficar el espectro (FFT), como en `analisis.py`.

## Relación con el curso

- `lab1.m`: muestreo y cuantización (convertir una señal analógica en números de r bits).
- `recua_02_20261.m`: recuantización / compresión y medición de calidad con SNR.
- `prueba1.m`: muestreo de una señal real (EMG) con un microcontrolador, que es la primera etapa del prototipo.
