# UNIVERSIDAD PERUANA DE CIENCIAS APLICADAS
**Procesamiento Digital de Señales (EL222)**
**Sección:** [completar]

**Tema:**
"Sistema de adquisición y procesamiento digital de señales EMG para el control intuitivo de un brazo robótico asistente en entornos de laboratorio con riesgo biológico o químico"

**Profesor:**
Oscar Ucchelly Romero Cortez

**Integrantes:**
* Altamirano Almeuda, Oscar Fabian - u20231g826
* Pari Menendez, Marcos Alejandro - u20241e420
* Cruz Soto, Samir Fernando - u20241d786
* Elescano Leon, Pierina Antonela - u202313290

**2026-2**

---

**Resumen** — El proyecto tiene como objetivo el desarrollo de un sistema de adquisición y procesamiento digital de señales electromiográficas de superficie (sEMG) que permita controlar un brazo robótico asistente de cuatro grados de libertad mediante la contracción voluntaria de los músculos del antebrazo y del brazo. El sistema utiliza dos sensores MyoWare 2.0, cuya salida analógica sin procesar es digitalizada por el conversor analógico-digital de 12 bits de un ESP32 a una frecuencia de muestreo de 1 kHz por canal. Las muestras se transmiten a una Raspberry Pi, donde se aplica una cadena de procesamiento digital compuesta por eliminación de la componente DC, un filtro notch IIR de 60 Hz para suprimir la interferencia de la red eléctrica, un filtro pasa-banda Butterworth de cuarto orden entre 20 y 450 Hz, rectificación de onda completa y cálculo de la envolvente RMS en ventanas de 200 ms. A partir de características temporales y espectrales (RMS, MAV, longitud de forma de onda, cruces por cero y frecuencia mediana) y de una calibración individual basada en la contracción voluntaria máxima (MVC), el sistema reconoce cuatro comandos (abrir pinza, cerrar pinza, subir y bajar). Como aporte, se incorpora una red neuronal convolucional (CNN) sencilla que aprende a reconocer la intención de movimiento del usuario a partir de ventanas de 200 ms de la señal filtrada, y se compara con un método base de umbrales. Los comandos reconocidos son traducidos por el ESP32 en señales de paso y dirección para los motores paso a paso del brazo. La propuesta busca que personas sin formación en ingeniería, como médicos o técnicos de laboratorio, puedan operar un robot asistente a distancia con gestos naturales, reduciendo su exposición directa a muestras y sustancias peligrosas.
**Palabras claves:** electromiografía de superficie, procesamiento digital de señales, filtrado digital, interfaz humano-robot, red neuronal convolucional, brazo robótico, ESP32.

**Abstract** — This project aims to develop a surface electromyography (sEMG) acquisition and digital signal processing system to control a four-degree-of-freedom assistive robotic arm through voluntary contractions of the forearm and arm muscles. Two MyoWare 2.0 sensors provide raw analog signals that are digitized by the 12-bit ADC of an ESP32 at 1 kHz per channel and streamed to a Raspberry Pi. The processing chain includes DC removal, a 60 Hz IIR notch filter to suppress power-line interference, a fourth-order 20–450 Hz Butterworth band-pass filter, full-wave rectification and a 200 ms RMS envelope. Using time- and frequency-domain features (RMS, MAV, waveform length, zero crossings and median frequency) together with a per-user maximum voluntary contraction (MVC) calibration, the system recognizes four commands (open gripper, close gripper, raise and lower). As a contribution, a simple convolutional neural network (CNN) learns to recognize the user's movement intention from 200 ms windows of the filtered signal, and is compared against a threshold-based baseline. The recognized commands are converted by the ESP32 into step and direction signals for the arm stepper motors. The proposal enables people without an engineering background, such as physicians or laboratory technicians, to teleoperate an assistive robot with natural gestures, reducing their direct exposure to hazardous samples and substances.
**Keywords:** surface electromyography, digital signal processing, digital filtering, human-robot interface, convolutional neural network, robotic arm, ESP32.

---

## I. SITUACIÓN PROBLEMÁTICA

### A. Contexto
En los laboratorios clínicos, químicos y farmacéuticos el personal manipula diariamente muestras biológicas y sustancias peligrosas. La manipulación manual de tubos de sangre, fluidos corporales y reactivos sigue siendo una fuente importante de accidentes laborales e infecciones; estudios realizados en laboratorios clínicos de Colombia y Cuba reportan una alta incidencia de accidentes con riesgo biológico durante la manipulación de sangre y fluidos [1][2]. La Organización Mundial de la Salud recomienda, como medida prioritaria de bioseguridad, minimizar el contacto directo del operador con el material infeccioso [3]. [Completar con una cifra reciente de accidentes laborales en laboratorios del Perú, por ejemplo de MINSA, INS o EsSalud.]

En este escenario, la automatización robótica ha demostrado ser una estrategia eficaz para reducir la exposición del personal y mejorar la seguridad, la eficiencia y la precisión en tareas repetitivas [4]. Sin embargo, la mayoría de los brazos robóticos se operan mediante joysticks de múltiples ejes, interfaces de programación o consolas de enseñanza (teach pendants), lo que exige una formación técnica que los médicos, tecnólogos médicos y técnicos de laboratorio normalmente no poseen. Esta brecha de familiarización hace que el robot se perciba como una herramienta compleja y limita su adopción fuera de los entornos de ingeniería.

Un caso de uso concreto es el traslado de tubos de muestras o recipientes con reactivos desde una zona de riesgo hacia una gradilla o zona de análisis, operado por un técnico que se encuentra fuera del área de exposición. Un sistema que permita mover el robot con los mismos gestos que la persona realizaría con su propio brazo, como cerrar el puño para cerrar la pinza o flexionar el codo para elevar el brazo, reduciría el tiempo de aprendizaje y haría la teleoperación accesible para cualquier usuario.

### B. Justificación
La electromiografía de superficie registra de forma no invasiva la actividad eléctrica que generan las unidades motoras durante la contracción muscular, y es la base del control de las prótesis mioeléctricas desde hace décadas [5][6]. Por ello, constituye una interfaz natural entre la intención de movimiento de una persona y un actuador mecánico, sin necesidad de aprender comandos ni un control complejo. Además, a diferencia de las interfaces por voz, la señal EMG no se ve afectada por el ruido ambiental del laboratorio ni por el uso de mascarillas o respiradores.

Por otro lado, la señal EMG de superficie tiene una amplitud del orden de microvoltios a pocos milivoltios y una banda útil aproximada de 20 a 450 Hz, y está contaminada por la interferencia de la red eléctrica (60 Hz en el Perú), por artefactos de movimiento de baja frecuencia y por ruido de alta frecuencia [5][7]. Esto convierte al proyecto en un caso de aplicación directa de los contenidos del curso: muestreo y cuantización, diseño de filtros digitales FIR e IIR, análisis espectral mediante la Transformada Rápida de Fourier (FFT) y extracción de características en ventanas de tiempo. Investigaciones recientes han demostrado que es posible clasificar gestos a partir de sEMG con sensores de bajo costo y microcontroladores como el ESP32, con latencias inferiores a 100 ms [8][9].

Finalmente, el costo total estimado de los materiales del prototipo (aproximadamente S/. 824.00) es varios órdenes de magnitud menor que el de un sistema comercial de teleoperación o de adquisición electromiográfica de grado clínico. Estos tres aspectos en conjunto fundamentan la necesidad de desarrollar un sistema de control mioeléctrico de bajo costo que permita a usuarios no especializados operar un robot asistente de forma intuitiva y segura.

### C. Viabilidad
La viabilidad del proyecto se analizará desde las perspectivas técnica, logística, económica y operativa, con el propósito de garantizar que la propuesta pueda ejecutarse de manera exitosa.

En cuanto al aspecto técnico, el equipo de proyecto cuenta con estudiantes en formación en electrónica, biomédica y programación. La implementación es viable gracias a que el ESP32 dispone de un ADC de 12 bits capaz de muestrear a 1 kHz por canal, frecuencia que cumple el criterio de Nyquist para la banda útil del EMG, y de suficientes salidas digitales para generar las señales de paso y dirección de los drivers A4988 que controlan los motores paso a paso. El procesamiento digital se desarrollará en Python con las librerías NumPy y SciPy, ampliamente documentadas, y ya se cuenta con un script de adquisición y análisis funcional. Asimismo, un trabajo previo del curso demostró la factibilidad de construir y controlar un brazo robótico impreso en 3D para el transporte de muestras [4].

Por el lado logístico, los sensores MyoWare 2.0, los electrodos de Ag/AgCl, los motores paso a paso NEMA 17 y los drivers A4988 son de fácil adquisición en el mercado local o mediante distribuidores en línea. El ESP32 y la Raspberry Pi ya se encuentran disponibles en el equipo, y el software se desarrollará con Arduino IDE y Python, ambos de libre acceso.

Por otro lado, en el aspecto operativo, el proyecto se desarrollará en los laboratorios de la universidad, que cuentan con fuentes de alimentación, osciloscopios e impresoras 3D. Por seguridad eléctrica, durante las pruebas con electrodos colocados en el usuario, todo el circuito en contacto con la persona se alimentará únicamente con batería y la computadora se mantendrá desconectada de la red eléctrica.

Finalmente, el financiamiento es autogestionado por los integrantes, sin requerir una inversión que comprometa la continuidad del proyecto.

---

## II. ESTADO DEL ARTE
Para el desarrollo de este proyecto se analizaron investigaciones sobre control mioeléctrico de dispositivos robóticos y sobre brazos robóticos aplicados a laboratorios. En cuanto a los fundamentos, De Luca [5] establece las bases del uso de la electromiografía de superficie, sus fuentes de ruido y su banda de frecuencias útil, mientras que Hermens et al. [7] definen, a través del proyecto SENIAM, las recomendaciones para la colocación de electrodos y las características de los sensores. Hudgins, Parker y Scott [6] propusieron el esquema clásico de control multifuncional basado en características temporales de la señal (valor absoluto medio, cruces por cero y longitud de forma de onda), y Phinyomark et al. [10] compararon decenas de características de EMG y concluyeron que las de tipo temporal, como RMS, MAV y WL, ofrecen la mejor relación entre desempeño y costo computacional. Más recientemente, Atzori, Cognolato y Müller [14] demostraron que una red neuronal convolucional puede clasificar movimientos de la mano directamente a partir de ventanas de señal EMG, con una exactitud comparable a la de los métodos clásicos basados en características.

En segundo lugar, en aplicaciones de bajo costo, Cid et al. [11] desarrollaron una prótesis de mano robótica impresa en 3D controlada con sensores MyoWare y servomotores, validada con diez usuarios, y Hernández [12] implementó una prótesis de brazo robótico controlada por señales EMG. Anwer et al. [9] lograron un 92.3 % de exactitud en el reconocimiento de gestos y una latencia de 88 ms con un clasificador Random Forest ejecutado en un ESP32-S3, y Kho [8] comparó 18 modelos de clasificación para EMG de un solo canal con un biosensor de aproximadamente 13 USD, concluyendo que los modelos ligeros son la mejor opción para microcontroladores. Sin embargo, todos estos trabajos coinciden en estar orientados a prótesis, donde el usuario lleva el dispositivo puesto, y no a la teleoperación de un robot que mantenga al operador alejado de una zona de riesgo.

Finalmente, como antecedente directo dentro del curso, Bolívar, Correa y Quispe [4] desarrollaron un brazo robótico para el transporte remoto de muestras clínicas controlado por comandos de voz, con una Raspberry Pi 5 y un Arduino Uno. Su trabajo valida el contexto de aplicación y la plataforma mecánica, pero el control por voz depende de la calidad del audio y del ruido ambiental, limitación que el presente proyecto aborda reemplazando la voz por la señal EMG.

---

## III. APORTES DE INNOVACIÓN

### A. Interfaz mioeléctrica para teleoperación
A diferencia de las prótesis mioeléctricas, en las que el dispositivo se lleva puesto, el sistema propuesto emplea la señal EMG del usuario para controlar a distancia un brazo robótico independiente. De este modo, el operador permanece fuera de la zona de riesgo mientras el robot manipula las muestras o sustancias peligrosas. Los gestos se eligieron de forma que correspondan con el movimiento que el robot realiza, lo que reduce la curva de aprendizaje de usuarios sin formación en ingeniería.

### B. Cadena completa de procesamiento digital en un sistema de bajo costo
El proyecto implementa y justifica cada etapa de procesamiento de la señal: muestreo a 1 kHz con cuantización de 12 bits, eliminación de la componente DC, filtro notch IIR de 60 Hz, filtro pasa-banda Butterworth de 20 a 450 Hz, rectificación y envolvente RMS. Cada etapa se valida con gráficas en el dominio del tiempo y de la frecuencia (FFT y densidad espectral de potencia por el método de Welch) antes y después de su aplicación, así como con la respuesta en frecuencia de los filtros diseñados.

### C. Calibración rápida por usuario
Dado que la amplitud de la señal EMG varía entre personas y entre sesiones, el sistema incorpora una rutina de calibración en la que el usuario realiza contracciones de reposo y de contracción voluntaria máxima (MVC). A partir de ellas se normalizan las características y se calculan los umbrales de decisión de cada comando, con el objetivo de que cualquier persona pueda empezar a utilizar el sistema en menos de dos minutos.

### D. Interfaz robusta frente al entorno del laboratorio
A diferencia del control por voz, la señal EMG no se ve afectada por el ruido ambiental, por conversaciones cercanas ni por el uso de mascarillas o respiradores. Adicionalmente, la interfaz en PC o tablet muestra en tiempo real la señal, la envolvente y el comando detectado, lo que brinda retroalimentación visual al usuario y facilita su aprendizaje.

### E. Reconocimiento de intención de movimiento con una red neuronal convolucional
Además del método de umbrales, el sistema incorpora una red neuronal convolucional (CNN) que aprende por sí misma a diferenciar los gestos del usuario. En lugar de definir a mano qué valor de la señal corresponde a cada comando, se graban varias repeticiones de cada gesto, se dividen en ventanas de 200 ms de la señal ya filtrada de ambos canales y se usan como ejemplos para entrenar la red. La CNN es pequeña, con dos capas convolucionales y una capa de salida, y clasifica cada ventana en cinco clases: los cuatro comandos y una clase de reposo, que evita que el robot se mueva cuando el usuario no tiene intención de hacerlo.

La red se programa en Python con la librería Keras y se entrena en Google Colab, sin necesidad de equipos especiales; luego se ejecuta en la Raspberry Pi o en la PC para reconocer los gestos en tiempo real. Finalmente, se compara con el método de umbrales en exactitud y tiempo de respuesta, lo que permite mostrar cuánto mejora el reconocimiento al combinar el procesamiento digital de la señal con el aprendizaje automático.

---

## IV. OBJETIVOS

### A. Hardware
Diseñar e implementar la etapa de adquisición de señales EMG de dos canales empleando sensores MyoWare 2.0 con electrodos de superficie de Ag/AgCl colocados sobre los músculos flexores del antebrazo y el bíceps, digitalizados por el ADC de 12 bits del ESP32 a una frecuencia de muestreo de 1 kHz por canal. Asimismo, ensamblar un brazo robótico de cuatro grados de libertad impreso en 3D (PLA), accionado por motores paso a paso NEMA 17 controlados mediante drivers A4988, con una alimentación independiente para los motores y una alimentación por batería para el circuito en contacto con el usuario.

### B. Software y procesamiento digital
Desarrollar los diagramas de bloques y de flujo que estructuren la arquitectura del sistema. En base a ello, implementar el firmware del ESP32 en Arduino IDE para el muestreo periódico y la transmisión de datos, y el software de procesamiento en Python sobre la Raspberry Pi, que aplique la cadena de filtrado digital (notch de 60 Hz y pasa-banda Butterworth de 20 a 450 Hz), calcule la envolvente RMS y las características RMS, MAV, WL, ZC y frecuencia mediana, y traduzca la señal en al menos cuatro comandos que se envíen al ESP32 para el accionamiento de los motores paso a paso. Asimismo, grabar un conjunto de repeticiones de cada gesto y entrenar con ellas una red neuronal convolucional sencilla que reconozca la intención de movimiento del usuario a partir de ventanas de 200 ms de la señal filtrada, comparando su desempeño con el método de umbrales.

### C. Validación del funcionamiento
Verificar la calidad de la adquisición, el desempeño del procesamiento y la usabilidad del sistema mediante pruebas experimentales con usuarios sin formación en ingeniería, cuantificando la tasa de acierto de los comandos, la latencia entre la contracción y el movimiento del robot y el tiempo de ejecución de una tarea de transporte.

Pruebas experimentales:
1.  **Prueba de calidad de la señal:** Consiste en registrar la señal EMG en reposo y en contracción para cada canal, calcular la relación señal a ruido (SNR) antes y después del filtrado, y verificar en el espectro la atenuación de la componente de 60 Hz y de los artefactos de baja frecuencia. Se comprobará además que la frecuencia de muestreo efectiva se mantenga en 1 kHz.
2.  **Prueba de reconocimiento de comandos:** Consiste en que al menos cinco usuarios, luego de la calibración, realicen 20 repeticiones de cada uno de los cuatro gestos. Se construirá una matriz de confusión y se calculará la tasa de acierto por comando, con una meta igual o mayor al 85 %, así como la latencia del sistema, con una meta menor a 300 ms. Esta prueba se realizará tanto con el método base de umbrales como con la CNN, para comparar la exactitud y la latencia de ambos métodos.
3.  **Prueba de tarea y usabilidad:** Consiste en que los usuarios trasladen un tubo de ensayo desde una posición inicial hasta una gradilla utilizando únicamente el control por EMG. Se registrará el número de intentos exitosos, el tiempo de ejecución en tres intentos consecutivos, para evidenciar la curva de aprendizaje, y el tiempo de calibración requerido.

---

## V. MATERIALES

Para el desarrollo del proyecto se separan dos circuitos: el circuito de adquisición, en contacto con el usuario y alimentado únicamente por batería, y el circuito de potencia de los motores paso a paso, con fuente independiente de 12 V y tierra común solo en el lado del ESP32. Esta separación reduce el ruido que los motores introducen en la señal EMG y protege al usuario. A continuación se presentan los análisis comparativos de los componentes principales:

**Tabla 1. Comparación de sensores EMG de superficie**

| Criterio | MyoWare 2.0 | Gravity Analog EMG (OYMotion) | BioAmp EXG Pill |
| :--- | :--- | :--- | :--- |
| Salidas | Señal cruda (RAW), rectificada y envolvente | Señal amplificada y filtrada | Señal cruda |
| Voltaje | 3.3 V - 5 V | 3.3 V - 5 V | 5 V |
| Electrodos | Ag/AgCl desechables con gel | Secos reutilizables | Ag/AgCl desechables con gel |
| Montaje | Módulo listo para usar | Módulo listo para usar | Requiere soldadura y ensamble |
| Costo referencial | S/. 150.00 | S/. 140.00 | S/. 50.00 |
| Conclusión | Se eligió el MyoWare 2.0 porque entrega la señal cruda necesaria para implementar el filtrado digital propio, funciona a 3.3 V, compatible con el ESP32, y cuenta con amplia documentación técnica [13]. | | |

**Tabla 2. Comparación de unidades de adquisición**

| Criterio | Arduino Uno | ESP32 DevKit V1 |
| :--- | :--- | :--- |
| Resolución del ADC | 10 bits | 12 bits |
| Frecuencia de reloj | 16 MHz | 240 MHz (doble núcleo) |
| Voltaje lógico | 5 V | 3.3 V |
| Comunicación | UART, I²C, SPI | UART, I²C, SPI, WiFi, Bluetooth |
| Costo referencial | S/. 40.00 | S/. 35.00 (disponible en el equipo) |
| Conclusión | | Se eligió el ESP32 por su mayor resolución y velocidad, su compatibilidad con la salida de 3.3 V del sensor y la posibilidad de transmitir datos de forma inalámbrica. |

**Tabla 3. Comparación de motores para las articulaciones**

| Criterio | Servomotor MG996R | Motor PaP 28BYJ-48 | Motor PaP NEMA 17 (17HS4401) |
| :--- | :--- | :--- | :--- |
| Tipo | Servomotor con control PWM | Paso a paso unipolar | Paso a paso bipolar |
| Resolución | Depende del potenciómetro interno | 5.625° por paso (con reducción interna) | 1.8° por paso (200 pasos/vuelta), con micropasos |
| Torque de retención | 9.4 - 11 kg·cm | ~0.3 kg·cm | ~4 kg·cm |
| Rango de giro | 0° - 180° | Continuo (360°) | Continuo (360°) |
| Voltaje | 4.8 - 6 V | 5 V | 12 - 24 V (mediante driver) |
| Costo referencial | S/. 26.00 | S/. 12.00 | S/. 45.00 |
| Conclusión | | | Se eligió el motor NEMA 17 por su precisión de posicionamiento, su giro continuo y su capacidad de mantener la posición con torque de retención, lo que permite movimientos repetibles del brazo. |

**Tabla 4. Lista de materiales finales para el proyecto**

| N° | Material | Cant. | Precio |
| :--- | :--- | :--- | :--- |
| 1 | Sensor EMG MyoWare 2.0 | 2 | S/. 300.00 |
| 2 | Electrodos de superficie Ag/AgCl (paquete de 50) | 1 | S/. 30.00 |
| 3 | Plataforma de desarrollo ESP32 DevKit V1 | 1 | S/. 35.00 |
| 4 | Raspberry Pi (disponible en el equipo) | 1 | S/. 0.00 |
| 5 | Motor paso a paso NEMA 17 (17HS4401) | 4 | S/. 180.00 |
| 6 | Driver de motor paso a paso A4988 | 4 | S/. 40.00 |
| 7 | Capacitores de desacople 100 µF para drivers | 4 | S/. 4.00 |
| 8 | Fuente de alimentación 12 V - 5 A | 1 | S/. 40.00 |
| 9 | Batería portátil (power bank) 5 V | 1 | S/. 40.00 |
| 10 | Impresión 3D de la estructura del brazo robótico (PLA) | 1 | S/. 120.00 |
| 11 | Protoboard, cables y conectores | 1 juego | S/. 15.00 |
| 12 | Tubos de ensayo y gradilla para pruebas | 1 juego | S/. 20.00 |

El costo total estimado del prototipo físico es de aproximadamente S/. 824.00 (equivalente a unos $ 220.00 USD). Los precios son referenciales y se actualizarán con las cotizaciones del mercado local. Esto cumple los límites con fines académicos de viabilidad económica.

---

## VI. CRONOGRAMA
El proyecto se desarrolla a lo largo de las quince semanas del ciclo académico y organiza quince tareas en cinco bloques: planificación, adquisición de la señal, procesamiento digital, integración con el brazo robótico, y validación y entregables. Hasta la semana 7, correspondiente a la entrega del trabajo parcial, se completan la definición de la propuesta, el estado del arte, el presente documento, la compra de componentes y la adquisición inicial de la señal EMG. A partir de la semana 8 se desarrollan la caracterización de la señal, el diseño de los filtros, la extracción de características, la calibración y el entrenamiento de la CNN; en paralelo, se imprime y ensambla el brazo robótico y se implementa el control de los motores paso a paso, para luego integrar ambos sistemas. Las tareas de validación aseguran pruebas en cada etapa, y el diagrama de Gantt de la Figura 1 marca los dos hitos principales: el trabajo parcial en la semana 7 y la exposición final en la semana 15.

![Fig. 1. Diagrama de Gantt del proyecto de la semana 1 a la 15.](figuras/diagrama_gantt.png){ width=100% }

**Tabla 5. Actividades del cronograma**

| N° | Actividad | Bloque | Semanas |
| :--- | :--- | :--- | :--- |
| 1 | Definición de la propuesta y revisión de trabajos previos | Planificación | S1 - S3 |
| 2 | Estado del arte y documento de proyecto | Planificación | S3 - S7 |
| 3 | Compra de sensores y componentes | Planificación | S5 - S7 |
| 4 | Montaje de sensores y adquisición de la señal cruda | Adquisición | S6 - S7 |
| 5 | Caracterización de la señal (ruido de 60 Hz, SNR) | Adquisición | S8 - S9 |
| 6 | Diseño de filtros digitales y envolvente RMS | Procesamiento digital | S8 - S10 |
| 7 | Extracción de características y calibración MVC | Procesamiento digital | S10 - S11 |
| 8 | Grabación de gestos y entrenamiento de la CNN | Procesamiento digital | S11 - S12 |
| 9 | Impresión 3D y ensamblado del brazo robótico | Integración | S8 - S11 |
| 10 | Control de motores paso a paso con ESP32 y drivers | Integración | S11 - S12 |
| 11 | Integración EMG, comandos y brazo robótico | Integración | S12 - S13 |
| 12 | Prueba de calidad de la señal | Validación y entregables | S10 |
| 13 | Pruebas de reconocimiento (umbrales vs. CNN) | Validación y entregables | S13 - S14 |
| 14 | Prueba de tarea y usabilidad con usuarios | Validación y entregables | S14 |
| 15 | Informe final, presentación y guion | Validación y entregables | S14 - S15 |

---

## VII. ALCANCES DEL PROYECTO

### A. Adquisición de señales EMG
El sistema permite la adquisición simultánea y continua de dos canales de señal EMG de superficie, ubicados sobre los músculos flexores del antebrazo y el bíceps. El ESP32 digitaliza la salida cruda de los sensores MyoWare 2.0 con su ADC de 12 bits a 1 kHz por canal, utilizando la calibración de fábrica del conversor, y transmite las muestras con su marca de tiempo hacia la unidad de procesamiento.

### B. Procesamiento digital de la señal
El sistema aplica en tiempo real la eliminación de la componente DC, un filtro notch de 60 Hz, un filtro pasa-banda Butterworth de cuarto orden de 20 a 450 Hz, la rectificación de onda completa y la envolvente RMS de 200 ms. Además, calcula las características RMS, MAV, WL, ZC y la frecuencia mediana, y genera las gráficas en el dominio del tiempo y de la frecuencia que documentan el efecto de cada etapa.

### C. Reconocimiento de comandos y control del brazo
El sistema reconoce cuatro comandos predefinidos (abrir pinza, cerrar pinza, subir y bajar) mediante dos métodos: un método base de umbrales calibrados para cada usuario y una red neuronal convolucional sencilla entrenada con repeticiones de cada gesto, que incluye una clase de reposo para no mover el robot cuando el usuario no lo desea. Cada comando se envía al ESP32, que genera las señales de paso y dirección para los motores paso a paso del brazo robótico a través de los drivers A4988, permitiendo tomar y trasladar un tubo de ensayo en un entorno de laboratorio simulado.

### D. Interfaz de calibración y visualización
El sistema cuenta con una interfaz en PC o tablet que guía la calibración de reposo y de contracción voluntaria máxima, y muestra en tiempo real la señal filtrada, la envolvente y el comando detectado, brindando retroalimentación visual al usuario.

### E. Alimentación segura del sistema
El circuito en contacto con el usuario se alimenta exclusivamente con batería, mientras que los motores paso a paso cuentan con una fuente de 12 V independiente. Esta separación reduce el ruido que los motores introducen en la señal EMG y evita que el usuario quede conectado a la red eléctrica.

---

## VIII. LIMITACIONES DEL PROYECTO

### A. Prototipo académico
El sistema fue concebido con fines educativos y de validación experimental dentro de un entorno de laboratorio simulado. No constituye un dispositivo médico ni industrial certificado, ni cumple con las normas de seguridad eléctrica para equipos en contacto con pacientes (IEC 60601) ni con protocolos de bioseguridad. Por ello, las pruebas se realizarán con tubos vacíos o con agua y no con muestras biológicas o sustancias peligrosas reales.

### B. Variabilidad de la señal EMG
La amplitud y el contenido espectral de la señal EMG varían entre usuarios y entre sesiones debido a la posición de los electrodos, la impedancia de la piel, el sudor, el tejido adiposo y la fatiga muscular. Esto obliga a realizar una calibración al inicio de cada sesión y puede reducir la tasa de acierto durante usos prolongados.

### C. Número limitado de comandos
Con dos canales de adquisición solo es posible distinguir de forma confiable un número reducido de gestos. El sistema se limita a cuatro comandos discretos y no contempla el control proporcional y simultáneo de todas las articulaciones del brazo robótico.

### D. Limitaciones del hardware de bajo costo
El ADC del ESP32 presenta no linealidad en los extremos de su rango, por lo que se trabajará en la zona media mediante la calibración de fábrica. Asimismo, los motores paso a paso operan en lazo abierto, sin encoder, por lo que una sobrecarga puede provocar pérdida de pasos y la posición inicial del brazo debe fijarse al encender el sistema. Tampoco se cuenta con realimentación de fuerza en la pinza.

### E. Datos de entrenamiento de la CNN
La red neuronal se entrenará con pocas grabaciones de un número limitado de usuarios, por lo que puede reconocer peor los gestos de personas nuevas. Por ello, cada usuario deberá grabar algunas repeticiones de los gestos antes de usar el sistema.

---

## REFERENCIAS

[1] E. Ochoa, G. Hernández y C. Trillos, "Accidentes laborales por riesgo biológico en trabajadores de laboratorio clínico. Yopal, Colombia," *Revista Médica del Instituto Mexicano del Seguro Social*, vol. 58, no. 2, pp. 144-151, 2020.

[2] F. Valdés, O. Perdomo y L. Salomón, "Accidentes con riesgo biológico en tres laboratorios de La Habana. Años 2013-2018," *Revista Cubana de Salud y Trabajo*, vol. 20, no. 2, pp. 57-64, 2019.

[3] Organización Mundial de la Salud, *Manual de bioseguridad en el laboratorio*, 3.ª ed. Ginebra, Suiza: OMS, 2004.

[4] Á. A. Bolívar Castro, N. A. Correa Ballen y J. L. Quispe Vega, "Prototipo de brazo robótico para el transporte remoto de muestras clínicas controlado por comandos de voz," Informe de trabajo, Procesamiento Digital de Señales, Universidad Peruana de Ciencias Aplicadas, Lima, Perú, 2026.

[5] C. J. De Luca, "The use of surface electromyography in biomechanics," *Journal of Applied Biomechanics*, vol. 13, no. 2, pp. 135-163, 1997.

[6] B. Hudgins, P. Parker y R. N. Scott, "A new strategy for multifunction myoelectric control," *IEEE Transactions on Biomedical Engineering*, vol. 40, no. 1, pp. 82-94, 1993.

[7] H. J. Hermens, B. Freriks, C. Disselhorst-Klug y G. Rau, "Development of recommendations for SEMG sensors and sensor placement procedures," *Journal of Electromyography and Kinesiology*, vol. 10, no. 5, pp. 361-374, 2000.

[8] C. V. L. Kho, "Pareto-optimal model selection for low-cost, single-lead EMG control in embedded systems," arXiv:2601.06516, ene. 2026. [En línea]. Disponible en: https://arxiv.org/abs/2601.06516

[9] M. Anwer, M. Fahad, A. Hasan, A. K. Hasan, F. Shah y R. Khan, "Myoelectric control based on machine learning of a low-cost 7-DOF transhumeral prosthetic arm through TinyML," *Iqra Journal of Engineering and Computing*, 2026. [En línea]. Disponible en: https://journals.iqra.edu.pk/ojs/index.php/ijec/article/view/275

[10] A. Phinyomark, P. Phukpattaranont y C. Limsakul, "Feature reduction and selection for EMG signal classification," *Expert Systems with Applications*, vol. 39, no. 8, pp. 7420-7431, 2012.

[11] F. Cid, G. Schleyer, D. V. Lühr Sierra y P. Ulloa, "Inexpensive robotic hand prosthesis controlled by EMG signals: design, implementation and functional validation," en *Proc. IEEE Chilean Conf. on Electrical, Electronics Engineering, Information and Communication Technologies (ChileCon)*, 2025, doi: 10.1109/CHILECON66915.2025.11476516.

[12] R. Hernández Sánchez, "Prótesis humana de brazo robótico utilizando señales EMG," tesis de licenciatura, Universidad Nacional Autónoma de México, Ciudad de México, México, 2023.

[13] SparkFun Electronics y Advancer Technologies, "MyoWare 2.0 Muscle Sensor – Advanced Guide," s.f. [En línea]. Disponible en: https://cdn.sparkfun.com/assets/learn_tutorials/1/9/5/6/MyoWare_v2_AdvancedGuide-Updated.pdf

[14] M. Atzori, M. Cognolato y H. Müller, "Deep learning with convolutional neural networks applied to electromyography data: a resource for the classification of movements for prosthetic hands," *Frontiers in Neurorobotics*, vol. 10, art. 9, 2016, doi: 10.3389/fnbot.2016.00009.
