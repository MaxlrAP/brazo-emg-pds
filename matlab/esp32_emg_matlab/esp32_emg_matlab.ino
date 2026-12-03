// Firmware para usar con captura_emg.m (MATLAB).
// Protocolo: MATLAB envía 'I' -> el ESP32 toma N muestras a 1 kHz de un canal EMG,
// las guarda en memoria, imprime "Inicio de Datos" y luego un valor ADC (0-4095) por línea.
// Sensor: MyoWare 2.0 salida RAW -> GPIO34.
//
// SEGURIDAD: con electrodos puestos, alimentar con batería o laptop desconectada del cargador.

const int PIN_EMG = 34;
const uint32_t FS_HZ = 1000;               // frecuencia de muestreo
const uint32_t TS_US = 1000000UL / FS_HZ;  // periodo de muestreo (1000 us)
const int N = 5000;                        // 5 s de señal

uint16_t buffer_emg[N];

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);                 // 0..4095 (r = 12 bits)
  analogSetPinAttenuation(PIN_EMG, ADC_11db);
}

void loop() {
  if (Serial.available() && Serial.read() == 'I') {
    // 1) Muestreo: primero se guarda todo en memoria para que fs sea exacta
    uint32_t t_next = micros();
    for (int n = 0; n < N; n++) {
      while ((int32_t)(micros() - t_next) < 0) { }
      t_next += TS_US;
      buffer_emg[n] = analogRead(PIN_EMG);
    }
    // 2) Envío a MATLAB
    Serial.println("Inicio de Datos");
    for (int n = 0; n < N; n++) {
      Serial.println(buffer_emg[n]);
    }
  }
}
