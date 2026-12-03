// Adquisición de 2 canales EMG con ESP32 a 1 kHz por canal.
// Sensor: MyoWare 2.0, salida RAW (o cualquier sensor EMG con salida analógica 0–3.3 V).
// Conexiones: canal 1 -> GPIO34, canal 2 -> GPIO35 (ambos ADC1, compatibles con WiFi).
// Salida serie a 921600 baudios, una línea por muestra: t_us,ch1_mV,ch2_mV
//
// SEGURIDAD: con electrodos puestos, alimentar el ESP32 y el sensor solo con batería
// o con una laptop desconectada del cargador.

const int PIN_CH1 = 34;
const int PIN_CH2 = 35;
const uint32_t FS_HZ = 1000;                 // frecuencia de muestreo
const uint32_t TS_US = 1000000UL / FS_HZ;    // periodo de muestreo (1000 us)

uint32_t t_next;

void setup() {
  Serial.begin(921600);
  analogReadResolution(12);                  // 0..4095
  analogSetPinAttenuation(PIN_CH1, ADC_11db); // rango ~0..3.1 V
  analogSetPinAttenuation(PIN_CH2, ADC_11db);
  delay(500);
  Serial.println("t_us,ch1_mV,ch2_mV");
  t_next = micros();
}

void loop() {
  // Muestreo periódico: espera al siguiente instante n*Ts
  while ((int32_t)(micros() - t_next) < 0) { }
  uint32_t t = t_next;
  t_next += TS_US;

  // analogReadMilliVolts usa la calibración de fábrica del ADC (corrige parte de la no linealidad)
  uint32_t v1 = analogReadMilliVolts(PIN_CH1);
  uint32_t v2 = analogReadMilliVolts(PIN_CH2);

  Serial.print(t); Serial.print(',');
  Serial.print(v1); Serial.print(',');
  Serial.println(v2);
}
