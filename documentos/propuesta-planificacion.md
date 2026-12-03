# Propuesta de trabajo – Brazo robótico asistente controlado por señales EMG

Borrador para el avance (componente PLN de la rúbrica, 50 % de la nota). Cada sección corresponde a un criterio de la rúbrica. Lo marcado con **[completar]** necesita datos o fuentes del grupo.

---

## Título propuesto
**Sistema de adquisición y procesamiento digital de señales EMG para el control intuitivo de un brazo robótico asistente en entornos de laboratorio con riesgo biológico o químico**

(Título corto para la portada del PPT: *Brazo robótico asistente controlado por EMG*.)

---

## 1. Situación problemática (criterio PLN 1: contexto, justificación y viabilidad)

### Contexto
- En laboratorios clínicos, químicos y farmacéuticos el personal manipula muestras y sustancias peligrosas; los accidentes por riesgo biológico y químico siguen siendo frecuentes **[completar con 2–3 cifras de fuentes oficiales: OMS, MINSA/INS, DIGESA, o los artículos de Ochoa et al. 2020 y Valdés et al. 2019 que ya usó el Modelo 02]**.
- Los brazos robóticos ayudan a reducir esa exposición, pero **operarlos exige formación técnica**: joysticks con muchos ejes, interfaces de programación o teach pendants. Médicos, tecnólogos médicos o técnicos de laboratorio no suelen tener esa formación.

### Justificación
Una interfaz basada en la **actividad eléctrica del propio músculo (EMG)** permite que el usuario mueva el robot con gestos naturales de su brazo (cerrar el puño → cerrar la pinza; flexionar el codo → subir el brazo), sin aprender un lenguaje de mando ni un control complejo. Es la misma idea que las prótesis mioeléctricas, aplicada a la teleoperación.

> Cómo redactar la idea "tipo Tony Stark / Dr. Octopus": úsala como gancho en la exposición, pero en el informe formúlala como **"reducir la curva de aprendizaje para operar robots asistentes por parte de usuarios sin formación en ingeniería"**. Así es medible (tiempo para completar una tarea, tasa de aciertos de los comandos).

### Viabilidad
- **Técnica:** existen sensores EMG de superficie de bajo costo con salida analógica (MyoWare 2.0, Gravity EMG de OYMotion, BioAmp EXG Pill). El ESP32 muestrea sin problemas a 1 kHz por canal, que es lo que pide la banda útil del EMG (20–450 Hz). Los brazos de 4 GDL impresos en 3D (EEZYbotARM MK2) con servos MG996R ya funcionaron en un trabajo anterior del curso.
- **Económica:** presupuesto estimado de S/ 450–700 (ver sección 6).
- **Temporal:** el proyecto se divide en adquisición → procesamiento → clasificación → control del brazo → validación, con un Gantt de 8 semanas (sección 8).

---

## 2. Estado del arte y aportes de innovación (criterio PLN 2)

Buscar y resumir **3 a 5 trabajos similares**, cada uno con: qué hicieron, qué sensor y qué procesamiento usaron, y qué resultado obtuvieron. Fuentes candidatas que encontré (verificar y leer antes de citar):

1. Trabajo del propio curso: *Prototipo de brazo robótico para el transporte remoto de muestras clínicas controlado por comandos de voz* (Modelo 02). Es el antecedente directo: mismo tipo de brazo y contexto, pero control **por voz**.
2. Prótesis de brazo robótico con señales EMG (tesis UNAM): https://bibmacro-descubridor.dgb.unam.mx/Record/20.500.14330-TES01000839517
3. *Inexpensive Robotic Hand Prosthesis Controlled by EMG Signals* (Chile): https://investigadores.anid.cl//en/public_search/work?id=1008303
4. *Pareto-Optimal Model Selection for Low-Cost, Single-Lead EMG Control in Embedded Systems* (arXiv, 2026): https://arxiv.org/html/2601.06516v1
5. *Myoelectric Control … Low-Cost 7-DOF Transhumeral Prosthetic Arm through TinyML*: https://journals.iqra.edu.pk/ojs/index.php/ijec/article/view/275
6. Repositorio PUCP (revisar si es EMG/robótica): https://tesis.pucp.edu.pe/repositorio//handle/20.500.12404/17318

### Aportes de innovación (propuesta)
1. **Interfaz mioeléctrica para teleoperación en laboratorio**, no para prótesis: el usuario no lleva el robot puesto, lo controla a distancia y así se aleja de la zona de riesgo.
2. **Cadena de PDS completa y justificada en un sistema embebido de bajo costo**: filtro notch a 60 Hz (red eléctrica peruana), pasa-banda 20–450 Hz, rectificación, envolvente RMS y extracción de características, con gráficas en tiempo y frecuencia antes y después de cada etapa.
3. **Calibración por usuario** (umbral basado en la contracción voluntaria máxima, MVC) para que cualquier persona lo use en menos de 2 minutos de configuración.
4. Frente al Modelo 02 (voz): el EMG **no depende del ruido ambiental** del laboratorio y funciona aunque el operador lleve mascarilla o respirador.

---

## 3. Objetivos (criterio PLN 3: al menos 3, claros y coherentes)

### Objetivo general
Diseñar e implementar un sistema de adquisición y procesamiento digital de señales electromiográficas de superficie que permita a usuarios sin formación en ingeniería controlar un brazo robótico asistente de 4 grados de libertad en un entorno de laboratorio simulado.

### Objetivos específicos
1. **Adquisición:** implementar una etapa de adquisición de señales EMG de superficie de 2 canales (antebrazo y bíceps) con un ESP32, a una frecuencia de muestreo de 1 kHz y resolución de 12 bits, con transmisión de los datos a un procesador central.
2. **Procesamiento digital:** diseñar y aplicar una cadena de filtrado digital (notch de 60 Hz, pasa-banda Butterworth de 20–450 Hz) y de extracción de características (RMS, MAV, envolvente), evaluando su efecto mediante análisis temporal y espectral (FFT/densidad espectral de potencia).
3. **Clasificación y control:** desarrollar un algoritmo que traduzca las características EMG en al menos **4 comandos** (por ejemplo abrir pinza, cerrar pinza, subir, bajar) y los envíe a los servomotores del brazo robótico.
4. **Validación:** evaluar el sistema con usuarios sin formación en ingeniería mediante pruebas de tasa de acierto de comandos, latencia (objetivo < 300 ms) y tiempo de ejecución de una tarea de transporte de un tubo de muestra.

---

## 4. Alcances (criterio PLN 4)
1. Sistema de **2 canales EMG** de superficie con electrodos desechables o secos.
2. Reconocimiento de **4 comandos** (gestos) definidos previamente; no se busca control proporcional continuo de cada articulación.
3. Procesamiento en tiempo real en Raspberry Pi o PC (Python) y control de servos con el ESP32 vía PCA9685.
4. Brazo robótico de 4 GDL impreso en 3D, capaz de tomar y trasladar un tubo de ensayo vacío o con agua en un entorno de laboratorio **simulado**.
5. Interfaz en PC o tablet para calibración (MVC), visualización de la señal y del comando detectado.

## 5. Limitaciones (criterio PLN 4)
1. **Variabilidad entre usuarios y sesiones:** la señal cambia con la posición de los electrodos, el sudor, la grasa subcutánea y la fatiga, por eso se requiere calibrar en cada sesión.
2. **Número limitado de gestos:** con 2 canales solo se distinguen de forma fiable unos pocos comandos.
3. **ADC del ESP32:** es no lineal y ruidoso en los extremos del rango; se usará la calibración de fábrica y el rango medio.
4. **Prototipo académico:** sin validación clínica, sin certificación de seguridad eléctrica médica (IEC 60601) ni de bioseguridad. Por seguridad, el usuario solo se conecta a equipos **alimentados por batería** (nunca a la PC enchufada a la red).
5. Carga útil y precisión limitadas por los servos de bajo costo; no hay realimentación de fuerza en la pinza.

---

## 6. Materiales y costos (referencial, [completar] con precios locales)
| Cant. | Componente | Función |
|---|---|---|
| 2 | Sensor EMG MyoWare 2.0 (o Gravity EMG OYMotion / BioAmp EXG Pill) | Amplificar y filtrar la señal muscular |
| 1 bolsa | Electrodos Ag/AgCl desechables con gel | Contacto con la piel |
| 1 | ESP32 DevKit (ya tienen) | ADC 12 bits, muestreo a 1 kHz, control PWM |
| 1 | Raspberry Pi (ya tienen) o PC | Procesamiento en Python |
| 1 | PCA9685 | Controlador de 16 servos |
| 3 | Servo MG996R | Base, hombro y codo |
| 1 | Servo MG90S | Pinza |
| 1 | Fuente 5 V ≥ 5 A | Alimentación de servos |
| 1 | Power bank o batería | Alimentación aislada del lado del usuario |
| — | Impresión 3D EEZYbotARM MK2 | Estructura del brazo |

Incluir tablas comparativas de sensores EMG y de servos, como hizo el Modelo 02 (Tablas II y III).

### ¿Qué sensor EMG elegir?
- **Recomendado: MyoWare 2.0.** Es el más documentado, tiene salida **RAW** (la que necesitan para hacer el filtrado ustedes) además de la envolvente, y funciona a 3.3 V, compatible con el ESP32. Datasheet: https://cdn.sparkfun.com/assets/learn_tutorials/1/9/5/6/MyoWare_v2_AdvancedGuide-Updated.pdf
- **Alternativa: Gravity Analog EMG (OYMotion).** Usa electrodos secos reutilizables (no gastan electrodos), pero su salida ya viene filtrada, así que se luce menos el PDS propio.
- **Alternativa económica: BioAmp EXG Pill.** Es barato y entrega señal cruda, pero requiere soldar y armar.
- **Importante:** no basta con usar solo la salida ENV (envolvente) del MyoWare. Si el sensor ya hace todo el procesamiento, el aporte de PDS del curso queda débil.

---

## 7. Cadena de procesamiento digital (lo que más lucirá en el informe)
1. **Muestreo:** fs = 1000 Hz (Nyquist: la banda útil del EMG llega a ~450 Hz, así que fs ≥ 900 Hz). ADC de 12 bits → Δ = 3.3/4096 ≈ 0.8 mV; error de cuantización σ = Δ/√12.
2. **Eliminación de componente DC** (offset del sensor, ~Vcc/2).
3. **Filtro notch IIR a 60 Hz** (Q ≈ 30): interferencia de la red eléctrica en Perú.
4. **Filtro pasa-banda Butterworth de orden 4, 20–450 Hz:** elimina artefactos de movimiento (< 20 Hz) y ruido de alta frecuencia.
5. **Rectificación de onda completa** |x[n]|.
6. **Envolvente RMS** con ventana deslizante de 200 ms (N = 200 muestras) y solapamiento de 50 ms.
7. **Características por ventana:** RMS, MAV, longitud de forma de onda (WL), cruces por cero (ZC) y frecuencia mediana (útil para ver la fatiga).
8. **Decisión:** primero umbrales calibrados con la MVC de cada usuario; si alcanza el tiempo, un clasificador LDA o k-NN.
9. **Gráficas para el informe:** señal cruda vs. filtrada en el tiempo, espectro (FFT/PSD de Welch) antes y después del notch y del pasa-banda, envolvente con los umbrales marcados y la respuesta en frecuencia de los filtros diseñados.

---

## 8. Cronograma sugerido (8 semanas)
| Semana | Actividad |
|---|---|
| 1 | Planificación, estado del arte, compra de sensores. **Avance 1: adquisición de la señal cruda** |
| 2 | Caracterización de la señal: espectro, ruido de 60 Hz, SNR en reposo vs. contracción |
| 3 | Diseño e implementación de filtros y envolvente RMS |
| 4 | Extracción de características y calibración MVC |
| 5 | Impresión y armado del brazo, control de servos con el ESP32 |
| 6 | Integración EMG → comandos → brazo |
| 7 | Pruebas con usuarios y tabla de resultados |
| 8 | Informe final, PPT, guion y ensayo de la exposición |

---

## 9. Qué mostrar en el avance de la próxima semana
- Problemática, estado del arte (3+ trabajos), objetivos, alcances y limitaciones (secciones 1–5 de este documento, ya redactadas en formato IEEE).
- Diagrama de bloques del sistema.
- Tabla de materiales y Gantt.
- **Adquisición:** foto del montaje (electrodos en el antebrazo + sensor + ESP32), una gráfica de la señal cruda en reposo vs. puño cerrado y su espectro (FFT) donde se vea el pico de 60 Hz. Los scripts en `adquisicion/` generan esas figuras.
