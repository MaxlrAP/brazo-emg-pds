# Revisión del avance "TP 2026-20"

Revisado el 14/10/2026. Está ordenado de lo más grave a lo menos grave. En general el documento está muy bien: el planteamiento (problema, estado del arte, aportes, objetivos, alcances y limitaciones) es sólido, y la sección VIII de análisis matemático tiene buen nivel. Los problemas son sobre todo **partes incompletas** y **contradicciones entre secciones**.

---

## 1. Lo que falta completar (lo más urgente)

| Dónde | Problema | Qué hacer |
|---|---|---|
| XI. Datos experimentales preliminares (A–E) | Las 5 subsecciones tienen **texto "Lorem ipsum"**. Si se entrega así, es lo primero que verá el profesor. | Llenarlas con capturas reales o, si aún no hay datos de alguna, borrar esa subsección. Como mínimo: foto del montaje, señal cruda en reposo vs. contracción y su espectro. |
| XV. Comparativa de estándares y normas | Sección **vacía**. | Llenarla o eliminarla. Si la llenan: SENIAM (colocación de electrodos), IEC 60601-1 (seguridad eléctrica en equipos en contacto con personas), manuales de bioseguridad OMS/INS ya citados. |
| XVI. Conclusiones preliminares | Sección **vacía**. | 3–4 conclusiones sobre lo avanzado (selección de componentes, diseño de la cadena de PDS, primeras capturas). |
| VII.A Diagrama de bloques | Tiene el pie "Fig. X" pero **no hay imagen**. | Insertar el diagrama de bloques. |
| X. Diagrama pictórico | **No hay imagen**, y el pie dice "Diagrama de flujo del algoritmo…" (copiado de la sección IX). | Insertar el pictórico y corregir el pie a "Diagrama pictórico del sistema". |
| VIII.G.2 Softmax | Dice "La capa final utilizará la función softmax:" y "La clase candidata será:" pero **faltan las dos ecuaciones**. | Añadir p_c = e^{z_c} / Σ_j e^{z_j} y ĉ = arg max_c p_c. |
| VIII.G.3 Evaluación comparativa | Subtítulo **sin contenido**. | Escribir 2–3 líneas: se compararán exactitud, matriz de confusión, falsas activaciones en reposo y latencia, con los mismos datos de prueba para ambos métodos. |

## 2. Contradicciones entre secciones

1. **Cuatro comandos no alcanzan para mover cuatro motores y una pinza.** El brazo tiene 4 motores PaP (base, hombro, codo y articulación adicional) + la pinza, pero solo hay 4 comandos (abrir pinza, cerrar pinza, subir, bajar). No se explica cómo se gira la base ni cómo se mueve cada articulación. Opciones: (a) que "subir/bajar" muevan hombro y codo juntos en trayectorias preprogramadas, y que la base gire a posiciones fijas (posición de agarre → posición de liberación); o (b) añadir un comando de "cambiar articulación". La (a) es más simple y encaja con la máquina de estados que ya describen.
2. **¿Tres estados o cinco clases?** El resumen y el aporte B hablan de "reposo, contracción y contracción sostenida", pero la CNN, el alcance C y la sección VIII.G hablan de 4 comandos + reposo. Falta una **tabla que diga qué combinación de canal y duración activa cada comando**. Ejemplo: canal 1 breve = cerrar pinza; canal 1 sostenida = abrir pinza; canal 2 breve = subir; canal 2 sostenida = bajar.
3. **El servomotor de la pinza desaparece en algunas partes.** El resumen, los objetivos, la Tabla IV y la arquitectura incluyen el MG996R para la pinza, pero el **alcance C** dice que todos los comandos van "a los motores paso a paso a través de los drivers A4988". Corregir para incluir el servo de la pinza.
4. **La CNN no aparece en los objetivos.** Está en el aporte D, la sección VIII.G, el diagrama de flujo, el alcance C, la limitación E y el Gantt, pero ningún objetivo específico la menciona. Añadir al objetivo 2 (Software): "…y entrenar una CNN sencilla para comparar su desempeño con el método de umbrales".
5. **Calibración distinta.** El alcance D habla de calibrar con "contracción voluntaria máxima", pero la sección VIII.F calibra solo con reposo (μ + kσ). Unificar: o añaden la MVC en VIII.F o la quitan del alcance.
6. **Características que no se usan.** El alcance B dice que se calculan RMS, MAV, WL, ZC y frecuencia mediana, pero la sección VIII solo desarrolla RMS y MAV. O se quitan WL, ZC y frecuencia mediana del alcance, o se agrega una subsección corta con sus fórmulas.
7. **Precios que no coinciden.**
   - MyoWare: Tabla II dice S/ 300 (parece por unidad) y Tabla V dice 2 unidades por S/ 300.
   - NEMA 17: Tabla IV dice S/ 80 por unidad y Tabla V dice 4 unidades por S/ 180 (S/ 45 c/u).
   - Raspberry Pi 5 a S/ 1000 parece alto; verificar el precio o, si ya la tienen, ponerla como "disponible en el equipo".
   - La Tabla V **no tiene costo total** (con los valores actuales suma S/ 1,844) y le faltan los tubos y la gradilla para las pruebas.

## 3. Errores técnicos y de fórmulas (sección VIII)

1. **VIII.A Nyquist:** escriben "f_s = 1000/2 = 500 Hz". Debe ser **f_N = f_s/2 = 500 Hz** (frecuencia de Nyquist), no f_s.
2. **VIII.B:** "código entero entre 0 y **4086**" → debe ser **4095**.
3. **VIII.C media:** la fórmula del valor medio no tiene la sumatoria. Debe ser x̄ = (1/N) Σ_{n=0}^{N-1} x[n].
4. **VIII.C en tiempo real:** restar la media de *todas* las muestras solo sirve para análisis offline. En tiempo real usen una media móvil, o expliquen que el pasa-banda de 20 Hz ya elimina la componente DC.
5. **VIII.F:** la fórmula de μ_R,i tampoco tiene la sumatoria, y **σ_R,i se usa pero nunca se define**. Agregar σ_R,i = sqrt( (1/(M−1)) Σ (R_i[m] − μ_R,i)² ).
6. **Antialiasing (sugerencia):** con f_s = 1 kHz y una banda útil hasta 450 Hz queda muy poco margen. Conviene decir que el filtro analógico interno del MyoWare actúa como antialiasing, o subir f_s a 2 kHz si el ESP32 lo permite.

## 4. Tablas

- **Tabla II, columna AD8232:** el AD8232 es un front-end de **ECG** (su propio datasheet [14] dice "Heart Rate Monitor"), no un sensor EMG. Además, su módulo comercial viene listo para usar, así que "requiere soldadura" no es correcto. Reemplazarlo por el BioAmp EXG Pill, o dejarlo pero decir explícitamente que fue descartado por estar diseñado para ECG.
- **Tabla IV:** la fila "Nota: Elaboración propia" quedó **dentro** de la tabla; moverla debajo.
- Las Tablas II y III tienen voltajes y costos sin referencia en algunas celdas (Gravity 3.3–5 V, costos). No es grave, pero sean consistentes.

## 5. Figuras

- Hay **cuatro "Fig. X"** (diagrama de bloques, diagrama de flujo, diagrama pictórico y cronograma). Numerar en orden: van del Fig. 1 al 8 y siguen 9, 10, 11 y 12. La rúbrica exige que las figuras estén numeradas y **referenciadas en el texto**.
- El **diagrama de flujo** está en tres imágenes con **fondo negro**: se verá mal impreso y no combina con el resto. Exportarlo con fondo blanco y, si es posible, en una sola figura (o "Fig. 10a, 10b, 10c").
- En la sección XII, la palabra "Fig." del texto y el pie del Gantt siguen **resaltados en amarillo**; quitar el resaltado.

## 6. Referencias (formato IEEE)

- La lista está numerada como "1. 2. 3."; en IEEE debe ser **[1], [2], [3]**.
- [16], [18], [19] y [20] no tienen URL ni año completo; [12] no tiene URL.
- Verifiqué que [3] Pieprzycki et al., *Sensors* 2025, existe. No pude confirmar [9] Baldeon y Furukawa (INTERCON 2025): revisen que el DOI abra correctamente.
- Baldeon y Furukawa [9] se describe dos veces casi igual (en II.B Justificación y en III Estado del arte). Dejar el detalle en una sola sección y en la otra solo citarlo.

## 7. Formato, redacción y ortografía

- **Portada:** la fecha "Lima, 03 de octubre de 2026" está resaltada en amarillo; actualizarla y quitar el resaltado.
- **Tabla de integrantes:** el código de Yampufé Pacheco (U20231F184) tiene estilo de **título** ("Heading 4") dentro de la celda; cambiarlo a texto normal.
- **Resumen:** "La **capacitación** bioeléctrica" → "La **captación** bioeléctrica". Además, el resumen no menciona el filtro notch; agregarlo ("…filtrado notch de 60 Hz y pasabanda…").
- **XIII. Alcances:** solo la A tiene letra; B, C, D y E quedaron como títulos sin letra, con otro estilo. Aplicar el mismo estilo de lista que la A.
- **Títulos inconsistentes:** "Materiales", "Limitaciones del proyecto", "Comparativa de estándares y normas" y "Conclusiones preliminares" están en minúsculas, mientras que el resto está en VERSALITAS/mayúsculas. Unificar.
- **Typos:** "Fig. 1 … acondicionamiento analógico. ." (doble punto); "ese el código" → "es el código"; "corresponde a los límites" → "corresponden a los límites"; "se seleccionarán k_on = 3" → "se seleccionan"; "Por tanto;" → "Por tanto,".
