# Guion de exposición
**Sistema de adquisición y procesamiento digital de señales EMG para el control de un brazo robótico asistente en la manipulación segura de tubos de muestra clínica**

Curso: Procesamiento Digital de Señales (1AEL0222), UPC · Prof. Oscar Ucchelly Romero Cortez
Presentación de apoyo: `Presentacion_TP_2026-201.pptx` (29 diapositivas)

---

## Cómo usar este guion

- Cada bloque indica la **diapositiva**, el **tiempo sugerido**, **qué hacer** en pantalla (entre corchetes) y **qué decir**. El texto está escrito para decirlo con naturalidad, no para leerlo palabra por palabra.
- El reparto entre los seis integrantes es una **sugerencia**: Expositor 1 a 6. Asignen los nombres según quién domina cada parte.
- Duración completa: **unos 26 minutos**. Si les dan menos tiempo, usen la **versión corta** del final.
- Las frases en *cursiva* son las ideas que no pueden faltar.

| Expositor | Diapositivas | Bloque | Tiempo |
|---|---|---|---|
| Expositor 1 | 1 a 6 | Apertura, introducción, contexto y justificación | ≈ 4 min |
| Expositor 2 | 7 a 12 | Viabilidad, problema central, estado del arte, innovación y objetivos | ≈ 5 min |
| Expositor 3 | 13 a 18 | Selección de materiales (Tablas II a V) | ≈ 5 min |
| Expositor 4 | 19 a 22 | Arquitectura, prototipo y cadena de procesamiento | ≈ 4 min |
| Expositor 5 | 23 a 26 | Umbrales, comparación con CNN y datos experimentales | ≈ 4.5 min |
| Expositor 6 | 27 a 29 | Cronograma, alcances, limitaciones, cierre y preguntas | ≈ 3.5 min |

---

## Expositor 1 · Apertura y situación problemática

### Diapositiva 1 · Portada (30 s)
[Toda la clase mira la portada. Señalar la gráfica de la derecha.]

"Buenos días, profesor; buenos días, compañeros. Somos el grupo de Procesamiento Digital de Señales y venimos a presentar nuestro proyecto: un brazo robótico asistente controlado con señales musculares.

Quiero que imaginen algo: mover un brazo robótico **sin tocar un solo botón**, solo contrayendo el músculo del antebrazo. Esta gráfica lo resume: en reposo la señal casi no se mueve y, cuando el músculo trabaja, la amplitud sube. *Todo nuestro proyecto consiste en detectar esa diferencia y convertirla en comandos.*"

### Diapositiva 2 · Ruta de la exposición (30 s)
[Recorrer los seis bloques de izquierda a derecha.]

"Vamos a recorrer seis bloques. Primero el problema que queremos resolver. Luego, qué se ha hecho antes y qué aportamos nosotros, con nuestros objetivos. Después el diseño del sistema y el procesamiento digital, que es el corazón del curso. Terminamos con los primeros resultados, el cronograma y los alcances del proyecto."

### Diapositiva 3 · ¿Qué es la señal sEMG? (1 min)
[Señalar la figura: neurona motora, músculo, electrodos y amplificador.]

"La electromiografía de superficie, o sEMG, registra la actividad eléctrica del músculo **sin agujas**, con electrodos pegados en la piel. Cuando el cerebro ordena una contracción, las unidades motoras se activan y esa actividad eléctrica llega a los electrodos.

Para que la señal sea confiable, seguimos la norma SENIAM: electrodos sobre el vientre del músculo, separados unos 20 mm, y un electrodo de referencia sobre una zona ósea. Nuestro sensor, el MyoWare 2.0, trabaja justo así y rechaza buena parte del ruido ambiental.

*La idea fuerza es esta: no buscamos reconocer gestos complejos como una prótesis. Nos basta distinguir de forma confiable el reposo, una contracción breve y una contracción sostenida.*"

### Diapositiva 4 · Portada de sección 01 (10 s)
[Pausa breve.]

"Antes de seguir, una pregunta: ¿cuántas superficies creen que toca un técnico de laboratorio con los guantes puestos durante un turno? Pensémoslo mientras vemos el contexto."

### Diapositiva 5 · Contexto (1 min)
[Señalar las tres tarjetas una por una; al final, la frase en rojo.]

"En un laboratorio clínico se reciben, clasifican y trasladan tubos con sangre y otros fluidos todos los días. Tres fuentes nos dicen que esto es un riesgo real:

- El manual del **CDC y NIH** indica que muchas veces no se sabe qué agente hay en una muestra hasta identificarlo, así que hay que asumir riesgo.
- La **OMS** pide evaluar el riesgo según el agente, el procedimiento, los equipos y el factor humano. Es el ciclo que ven a la derecha.
- En el Perú, el manual del **Instituto Nacional de Salud** reconoce la exposición a agentes biológicos, químicos y físicos al manipular muestras.

*En resumen: cada vez que se manipula un tubo hay riesgo de contacto directo, contaminación cruzada, caída del tubo o exposición accidental.*"

### Diapositiva 6 · Justificación (1 min)
[Comparar las dos columnas: izquierda clara, derecha oscura.]

"¿Qué se usa hoy? Guantes, mascarillas, cabinas de bioseguridad y pinzas. Ayudan, pero **no eliminan el contacto**: el operador igual sujeta tubos, pulsa botones o toca pantallas. Incluso los robots de laboratorio necesitan un joystick, una pantalla o programación previa.

Nuestra propuesta es una interfaz EMG: el comando nace de la contracción del músculo, funciona con guantes y mascarilla, no depende de la voz y es silenciosa.

Y esto no es ciencia ficción: Baldeon y Furukawa ya automatizaron el pipeteo de muestras de tuberculosis con un brazo robótico dentro de una cabina de bioseguridad. *La robótica en laboratorio ya existe; lo que falta es una interfaz de bajo contacto.* Le paso la palabra a mi compañero."

---

## Expositor 2 · Viabilidad, problema, estado del arte, innovación y objetivos

### Diapositiva 7 · Viabilidad (1 min)
[Recorrer las cuatro tarjetas; terminar en el costo.]

"¿Es posible hacerlo con lo que tenemos? Sí, por cuatro razones:

1. **Sensado accesible:** el MyoWare 2.0 entrega la señal cruda, así que podemos aplicar nuestro propio procesamiento.
2. **Cómputo disponible:** el ESP32 digitaliza a 1 kHz y la Raspberry Pi 5 procesa en Python.
3. **Actuación probada:** cuatro motores paso a paso NEMA 17 con drivers A4988 y un servo MG996R para la pinza.
4. **Seguridad eléctrica:** el circuito del usuario va con batería y los motores con una fuente de 12 V aparte.

Todo el prototipo cuesta alrededor de **1 844 soles**, y más de la mitad es la Raspberry Pi."

### Diapositiva 8 · Problema central (40 s)
[Leer la pregunta despacio, con pausa al final.]

"Con todo esto, nuestro problema central es:

*¿Cómo accionar un brazo robótico asistente con una interfaz de bajo contacto, intuitiva y basada en señales biomédicas, para manipular tubos de muestra clínica de forma segura?*

La respuesta tiene tres pasos: adquirir la señal EMG, procesarla digitalmente y traducir los estados del músculo en comandos. Y una aclaración importante: no reemplazamos ningún protocolo de bioseguridad. Es un prototipo académico que demuestra que la idea funciona."

### Diapositiva 9 · Portada de sección 02 (10 s)

"Antes de diseñar, revisamos qué se ha hecho con EMG y robótica, y encontramos un hueco claro."

### Diapositiva 10 · Estado del arte (1.5 min)
[No leer la tabla fila por fila. Señalar las tres líneas de la derecha y terminar en la tarjeta roja.]

"Revisamos seis trabajos y los agrupamos en tres líneas.

**Primera línea, gestos y prótesis:** Samadani y Kulić, Li y colaboradores, y Pieprzycki y colaboradores demuestran que el antebrazo tiene información suficiente para reconocer movimientos de la mano. Pero su objetivo es una prótesis o una mano biónica.

**Segunda línea, manipuladores con EMG:** Hassan y colaboradores es el trabajo más cercano al nuestro: controlan un brazo de 5 grados de libertad con 95 % de exactitud, pero usando un brazalete de 8 canales y clasificadores como SVM. Fukuda y colaboradores advierten algo importante: la señal EMG cambia entre usuarios, con el sudor y con la fatiga. Por eso nosotros calibramos al inicio de cada sesión.

**Tercera línea, robótica de laboratorio:** el trabajo de Baldeon y Furukawa manipula muestras dentro de una cabina, pero sin EMG.

*La brecha: no encontramos ningún trabajo que una las tres piezas: EMG, brazo asistente y manipulación de tubos clínicos.*"

### Diapositiva 11 · Aportes de innovación (1.5 min)
[Recorrer las cuatro tarjetas en orden.]

"Por eso planteamos cuatro aportes:

1. **Interfaz mioeléctrica externa:** no creamos un sensor nuevo; usamos la EMG como mando de un robot independiente, no de una prótesis pegada al cuerpo.
2. **Procesamiento y control integrados:** la señal procesada no termina en una gráfica; termina moviendo motores.
3. **Aplicación delimitada:** agarrar, trasladar y soltar tubos de muestra clínica, una necesidad real de bioseguridad.
4. **Control progresivo:** primero usamos umbrales, que son fáciles de explicar y livianos. Después los comparamos con una red neuronal convolucional pequeña, para ver si el aprendizaje automático mejora el reconocimiento."

### Diapositiva 12 · Objetivos (1 min)
[Leer el objetivo general; luego señalar las tres tarjetas.]

"Nuestro objetivo general es *diseñar e implementar un sistema de adquisición y procesamiento digital de señales EMG que controle un brazo robótico asistente mediante estados simples de actividad muscular, para manipular tubos de muestra clínica en condiciones controladas.*

Para lograrlo trabajamos en tres frentes:
- **Hardware:** integrar sensores, electrodos y ESP32 con los motores paso a paso, los drivers y la pinza.
- **Software:** programar el firmware y todo el procesamiento, desde quitar la componente DC hasta generar los comandos.
- **Validación:** medir la estabilidad de la señal, la precisión de activación, el tiempo de respuesta y la seguridad del agarre, siempre con tubos vacíos o con agua.

Ahora mi compañero les explica con qué lo construimos."

---

## Expositor 3 · Selección de materiales

### Diapositiva 13 · Portada de sección 03 (10 s)

"Veamos con qué construimos el sistema y por qué elegimos cada pieza."

### Diapositiva 14 · Resumen de la selección (1 min)
[Vista rápida de las tres decisiones; las tablas vienen después.]

"En cada bloque comparamos alternativas antes de elegir. En resumen: para el sensor elegimos el **MyoWare 2.0**; para la adquisición, el **ESP32**; y para mover el brazo, motores paso a paso **NEMA 17** con un servo **MG996R** en la pinza. Veamos el detalle en las tablas."

### Diapositiva 15 · Tabla II, sensores EMG (1 min)
[Señalar la columna resaltada y luego la franja de abajo.]

"Comparamos tres sensores. El **AD8232** es el más barato, 60 soles, pero hay que soldarlo y ensamblarlo. El **Gravity de OYMotion** usa electrodos secos y ya entrega la señal filtrada, lo que nos quitaría justamente la parte de procesamiento que queremos hacer. El **MyoWare 2.0** entrega tres salidas, entre ellas la señal cruda, y funciona a 3.3 V, igual que el ESP32.

*Lo elegimos porque nos deja aplicar nuestra propia cadena de procesamiento digital.*"

### Diapositiva 16 · Tabla III, unidad de adquisición (1 min)
[Señalar los tres números grandes de la derecha.]

"Entre Arduino Uno y ESP32, el ESP32 gana en todo:
- Su ADC es de **12 bits**, o sea 4096 niveles, contra 1024 del Arduino.
- Su reloj llega a 240 MHz, **15 veces más rápido**.
- Trabaja a 3.3 V, compatible con el sensor, y además tiene WiFi y Bluetooth.
- Y es **15 soles más barato**."

### Diapositiva 17 · Tabla IV, actuadores (1 min)
[Señalar las dos columnas resaltadas.]

"Aquí tenemos dos ganadores con roles distintos. El **MG90S** es muy débil: unos 2 kg·cm. El **MG996R** llega a 11 kg·cm y tiene engranaje metálico, ideal para cerrar la pinza sobre el tubo. Los **NEMA 17** mueven la base, el hombro, el codo y la muñeca porque avanzan 1.8° por paso, lo que nos da posiciones precisas y repetibles."

### Diapositiva 18 · Tabla V, lista de materiales (1 min)
[Recorrer la tabla por grupos; terminar en el total y la dona.]

"Esta es la lista completa. Por bloques: para la adquisición, dos sensores, los electrodos y el ESP32. Para el procesamiento, la Raspberry Pi 5. Para la actuación, cuatro NEMA 17, cuatro drivers A4988, el servo y los capacitores de desacople. Para la alimentación, la fuente de 12 V y la batería de 5 V, separadas. Y la estructura impresa en 3D.

*El total es de unos 1 844 soles.* Como muestra la dona, la Raspberry Pi representa el 54 % del costo." Le paso la palabra.

---

## Expositor 4 · Arquitectura, prototipo y cadena de procesamiento

### Diapositiva 19 · Arquitectura (1 min)
[Recorrer el diagrama de bloques de izquierda a derecha con el puntero.]

"El sistema tiene tres bloques.
- **Adquisición:** el MyoWare capta la actividad del músculo y el ESP32 la digitaliza a 1000 muestras por segundo y la envía.
- **Procesamiento:** la Raspberry Pi 5, en Python, limpia la señal, calcula la envolvente y decide qué comando corresponde.
- **Actuación:** el ESP32 envía los pulsos a los drivers A4988 de los motores y la señal de control al servo de la pinza.

*Un detalle clave: el usuario va alimentado con batería y los motores con su propia fuente de 12 V. Así el usuario nunca queda conectado a la etapa de potencia y el ruido de los motores no contamina la señal.*"

### Diapositiva 20 · Diagrama pictórico (40 s)
[Seguir el recorrido físico con el puntero.]

"Así se ve de punta a punta: electrodos en el antebrazo, el sensor MyoWare, el ESP32 con su batería, la Raspberry Pi que filtra y muestra la señal, los cuatro drivers con sus motores NEMA 17 para las articulaciones y el servo de la pinza. Abajo, la fuente de 12 V, separada del usuario."

### Diapositiva 21 · Portada de sección 04 (10 s)

"Ahora llegamos al corazón del curso: cómo pasamos de una señal ruidosa a un comando confiable."

### Diapositiva 22 · Cadena de procesamiento en 6 pasos (2 min)
[Ir tarjeta por tarjeta, diciendo en voz alta el número grande de cada una.]

"Son seis pasos:

1. **Muestreo a 1 kHz:** tomamos una muestra cada milisegundo. Por el teorema de Nyquist podemos representar hasta 500 Hz, y la banda útil de la EMG llega a 450 Hz.
2. **ADC de 12 bits:** 4096 niveles. Con 3.3 V, cada nivel vale unos 0.8 mV, y el error máximo de cuantización es la mitad: 0.4 mV.
3. **Quitar la componente DC:** el MyoWare entrega la señal montada sobre 1.65 V. Restamos el valor medio para centrarla en cero.
4. **Filtro notch a 60 Hz:** elimina el ruido de la red eléctrica. En frecuencia digital eso es 0.377 radianes por muestra.
5. **Pasabanda Butterworth de 20 a 450 Hz:** de cuarto orden. Deja pasar solo la banda muscular y quita los movimientos lentos y el ruido alto.
6. **Envolvente RMS de 200 ms:** se actualiza cada 50 ms y nos da un indicador estable de cuánto trabaja el músculo.

Abajo ven la ecuación en diferencias con la que se implementa cada sección del filtro. El procesamiento es causal: solo usa muestras presentes y pasadas, por eso puede funcionar en tiempo real." Le paso la palabra.

---

## Expositor 5 · Umbrales, CNN y datos experimentales

### Diapositiva 23 · Umbrales con histéresis (1.5 min)
[Señalar en la gráfica: la línea azul, el cruce de la roja y el pico pequeño de la derecha.]

"Con la envolvente RMS decidimos si hay activación. La línea azul es el RMS. Cuando supera la línea roja, de 35 mV, el sistema se **activa**, y solo se **desactiva** cuando baja de la línea naranja, de 30 mV. Esa franja entre las dos líneas es la **histéresis**: evita que el sistema parpadee entre encendido y apagado cuando la señal está justo en el límite. Fíjense en el pico pequeño de la derecha: no llega al umbral, así que no genera ningún comando.

¿De dónde salen esos umbrales? De una calibración: el usuario se queda en reposo, medimos el promedio y la variación de su RMS, y los umbrales se calculan a partir de eso. Además pedimos varias confirmaciones seguidas y medimos la duración de la contracción, para distinguir una contracción **breve** de una **sostenida**.

*Estos valores son de ejemplo; los reales salen de calibrar a cada usuario.*"

### Diapositiva 24 · Umbrales frente a CNN (1.5 min)
[Comparar las dos columnas y luego los tres números de la derecha.]

"Como comparación, entrenamos una red neuronal convolucional sencilla. La idea es simple: la red **aprende viendo ejemplos**. Grabamos varias repeticiones de cada gesto, las cortamos en ventanas de 200 ms, es decir 200 muestras por cada uno de los dos canales, y la red aprende a decir a cuál de **cinco clases** pertenece: reposo, abrir, cerrar, subir o bajar. La clase reposo es clave, porque evita que el robot se mueva sin querer.

La red tiene pocas capas, se programa en Keras, se entrena en Google Colab y puede correr en la Raspberry Pi.

Para comparar de forma justa usamos las mismas señales, el mismo filtrado y grabaciones de prueba que no se usaron para entrenar ni para calibrar. Medimos la exactitud, la matriz de confusión y el F1 por clase. *Si la red no mejora a los umbrales, los umbrales siguen siendo nuestro método principal.*"

### Diapositiva 25 · Portada de sección 05 (10 s)

"Y esto no se queda en la teoría: ya adquirimos las primeras señales."

### Diapositiva 26 · Datos experimentales preliminares (1.5 min)
[Señalar las tres figuras en orden y terminar en el 31 dB.]

"En la **figura 12** ven la señal cruda leída por el ESP32 con el MyoWare: se distinguen dos contracciones separadas por reposo. En la **figura 13**, la misma señal ya muestreada y lista para procesar. En la **figura 14** hicimos un experimento de re-cuantización: bajamos la resolución de 12 a 6 bits en bloques de 200 ms y medimos el error. La relación señal a ruido quedó en **31 dB**.

*Esto confirma que la adquisición funciona, y con estos registros vamos a diseñar los filtros y calibrar los umbrales.*" Le paso la palabra.

---

## Expositor 6 · Cronograma, alcances, limitaciones y cierre

### Diapositiva 27 · Cronograma (1 min)
[Señalar el Gantt y luego los dos hitos.]

"El proyecto dura 15 semanas, en cinco bloques: planificación, adquisición de la señal, procesamiento digital, integración con el brazo y validación.

Hasta la **semana 7**, que es este trabajo parcial, cerramos la planificación, el estado del arte, la selección de materiales, la arquitectura y la primera adquisición. Desde la semana 8 vienen los filtros, la calibración de umbrales, el entrenamiento de la CNN, el armado del brazo y las pruebas. El hito final es la **semana 15**, con el prototipo funcionando."

### Diapositiva 28 · Alcances y limitaciones (1.5 min)
[Primero la columna clara, luego la oscura.]

"**Lo que sí hará el prototipo:** leer dos canales EMG, del antebrazo y del bíceps, a 1 kHz y 12 bits; procesar en tiempo real; reconocer cuatro comandos (abrir pinza, cerrar pinza, subir y bajar); mostrar la señal y guiar la calibración en una PC o tablet, y mantener separada la alimentación del usuario y de los motores.

**Sus límites, dichos con honestidad:** es un prototipo académico, no un equipo médico, así que probaremos con tubos vacíos o con agua. La señal cambia entre personas y con la fatiga, por eso calibramos en cada sesión. Con dos canales solo tenemos cuatro comandos discretos, sin control proporcional. Los motores no tienen encoder ni sensor de fuerza. Y la CNN se entrenará con pocos usuarios.

*Cada limitación ya tiene su respuesta: calibración por sesión, posición inicial fija y grabaciones de cada usuario.*"

### Diapositiva 29 · Cierre (40 s)
[Señalar las tres ideas; pausa antes de "Preguntas".]

"Para cerrar, tres ideas:
1. **El problema es real:** manipular tubos clínicos implica riesgo y contacto.
2. **La solución se apoya en el procesamiento digital de señales:** filtrado de 20 a 450 Hz, notch de 60 Hz, envolvente RMS y umbrales calibrados.
3. **El prototipo ya está en marcha:** tenemos señales reales y vamos hacia la integración con el brazo.

*Un músculo, un comando, menos contacto.* Muchas gracias. Quedamos atentos a sus preguntas."

---

## Preguntas probables y respuestas cortas

| Pregunta | Respuesta sugerida |
|---|---|
| ¿Por qué muestrean a 1 kHz? | Porque la banda útil de la EMG llega a 450 Hz y por Nyquist necesitamos más del doble. Con 1 kHz representamos hasta 500 Hz. |
| ¿Por qué el notch en 60 Hz si 60 Hz está dentro de la banda EMG? | Porque la red eléctrica en Perú es de 60 Hz y mete mucho ruido. Usamos un notch estrecho (polos cerca del círculo unitario) para quitar solo esa frecuencia y perder lo mínimo de señal muscular. |
| ¿Por qué umbrales y no solo la CNN? | Los umbrales son fáciles de explicar, livianos y suficientes para cuatro comandos. La CNN es una comparación para ver si mejora; si no mejora, nos quedamos con los umbrales. |
| ¿Qué pasa con la fatiga o el sudor? | Cambian la amplitud de la señal. Por eso calibramos al inicio de cada sesión y usamos histéresis y confirmaciones para evitar activaciones falsas. |
| ¿Por qué RMS y no solo rectificar? | La rectificación sola sigue siendo ruidosa. El RMS en ventanas de 200 ms suaviza y da un indicador estable de la intensidad de la contracción. |
| ¿Es seguro para el usuario? | El circuito del usuario va solo con batería y está separado de la fuente de 12 V de los motores. Las pruebas son con tubos sin material biológico. |
| ¿Qué latencia tendrá? | Se suma la ventana RMS de 200 ms, el filtrado, las confirmaciones y la comunicación. Lo vamos a medir en la validación; el objetivo es que la respuesta se sienta inmediata para el usuario. |
| ¿Por qué Raspberry Pi y no solo el ESP32? | Para procesar en Python, visualizar la señal en tiempo real y correr la CNN. Si hiciera falta, una PC puede cumplir el mismo papel. |

---

## Versión corta (≈ 15 minutos)

Si el tiempo es limitado:
- **Saltar:** las portadas de sección (4, 9, 13, 21, 25) con solo una frase de transición, y la diapositiva 14 (resumen de materiales), porque las tablas ya lo cubren.
- **Acortar a 30 s:** las tablas II, III y IV (15 a 17): mencionar solo la opción elegida y el motivo de la franja inferior.
- **Acortar a 1 min:** la cadena DSP (22): decir solo los números grandes.
- **No recortar:** problema central (8), estado del arte (10), innovación (11), objetivos (12) y alcances y limitaciones (28). Son lo que más pesa en la rúbrica.

## Consejos para el día de la exposición

- Practiquen las transiciones: cada expositor termina con "le paso la palabra a…" y el siguiente empieza sin pausa.
- Miren al público, no a la pantalla. Usen el puntero solo para señalar figuras.
- Lleven el prototipo o, al menos, el sensor con el ESP32 para mostrar la señal en vivo si hay oportunidad.
- Ensayen con cronómetro al menos una vez la versión completa y una vez la corta.
