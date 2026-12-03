// ESP32: adquisición EMG de 2 canales a 1 kHz, recuantización por bloques (RQ)
// y envío por socket TCP (cliente) a la Raspberry Pi por la red WiFi "PDS".
//
// Basado en PRUEBA1PDS_corregido.ino (temporizador de hardware de 1 ms, core 3.x).
// Canal 1 -> GPIO34, canal 2 -> GPIO35 (ADC1: funciona con el WiFi encendido).
//
// Trama de 420 bytes cada 200 ms (ver raspberry/protocolo.py):
//   'E''M' | seq uint32 | t_ms uint32 | n uint16 |
//   por canal: media uint16 | fe_cod uint8 | sat uint8 | yp int8[200]
//
// SEGURIDAD: con electrodos puestos, alimentar el ESP32 y el MyoWare solo con batería.

#include <WiFi.h>

// ---------------- red y servidor ----------------
const char* SSID = "PDS";
const char* CLAVE = "pds12345";            // cambiar por la clave real de la red
const IPAddress IP_RPI(192, 168, 4, 10);   // IP fija de la Raspberry Pi
const uint16_t PUERTO = 5000;

// ---------------- muestreo ----------------
const int PIN_CH[2] = {34, 35};
const int N = 200;                // muestras por bloque (200 ms a 1 kHz)
const int NBUF = 4;               // bloques en cola (0.8 s de margen si el WiFi se demora)

// ---------------- recuantización (igual que recuantizacion_emg.m) ----------------
const float FACTOR = 2047.0;      // 2^12/2 - 1
const int QP = 31;                // 2^(6-1) - 1  -> 6 bits por muestra
const int QFE = 63;               // 2^6 - 1      -> 6 bits de factor de escala
const float FE_MAX = 2.0;         // el factor se codifica de 0 a 2 (contracciones fuertes)

struct Bloque {
  uint32_t seq;
  uint32_t t_ms;
  uint16_t adc[2][N];
};

Bloque bufs[NBUF];
QueueHandle_t colaLlenos;         // índices de bloques listos para enviar
hw_timer_t* timer = NULL;
TaskHandle_t tareaMuestreo;
volatile uint32_t descartados = 0;
WiFiClient cliente;

// La interrupción solo despierta a la tarea de muestreo (analogRead no va en la ISR)
void IRAM_ATTR onTimer() {
  BaseType_t despertar = pdFALSE;
  vTaskNotifyGiveFromISR(tareaMuestreo, &despertar);
  portYIELD_FROM_ISR(despertar);
}

// Núcleo 1: toma una muestra de cada canal cada 1 ms
void muestreo(void*) {
  uint32_t seq = 0;
  int b = 0, i = 0;
  for (;;) {
    ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    if (i == 0) {
      bufs[b].seq = seq;
      bufs[b].t_ms = millis();
    }
    bufs[b].adc[0][i] = analogRead(PIN_CH[0]);
    bufs[b].adc[1][i] = analogRead(PIN_CH[1]);
    if (++i == N) {
      // si la cola está llena (WiFi caído) el bloque se pierde, pero seq sigue
      // aumentando y la Raspberry Pi detecta el hueco
      if (xQueueSend(colaLlenos, &b, 0) == pdTRUE) b = (b + 1) % NBUF;
      else descartados++;
      seq++;
      i = 0;
    }
  }
}

// RQ de un canal: media del bloque, factor de escala de 6 bits y muestras de 6 bits
void recuantizar(const uint16_t* adc, uint8_t* salida) {
  uint32_t suma = 0;
  uint8_t sat = 0;
  for (int i = 0; i < N; i++) {
    suma += adc[i];
    if ((adc[i] == 0 || adc[i] == 4095) && sat < 255) sat++;
  }
  uint16_t media = (suma + N / 2) / N;
  float fe = 0;
  for (int i = 0; i < N; i++) fe = max(fe, fabsf((adc[i] - (float)media) / FACTOR));
  fe = min(fe, FE_MAX);
  uint8_t fe_cod = max((int)ceilf(fe / FE_MAX * QFE), 1);
  float escala = QP / (fe_cod * FE_MAX / QFE);

  memcpy(salida, &media, 2);
  salida[2] = fe_cod;
  salida[3] = sat;
  for (int i = 0; i < N; i++) {
    int q = lroundf((adc[i] - (float)media) / FACTOR * escala);
    salida[4 + i] = (int8_t)constrain(q, -QP, QP);
  }
}

void conectar() {
  if (WiFi.status() != WL_CONNECTED) {
    WiFi.begin(SSID, CLAVE);
    Serial.print("Conectando a la red PDS");
    while (WiFi.status() != WL_CONNECTED) { delay(250); Serial.print("."); }
    Serial.print("\nIP del ESP32: ");
    Serial.println(WiFi.localIP());
  }
  while (!cliente.connected()) {            // socket cliente -> servidor de la Raspberry Pi
    Serial.println("Conectando al servidor de la Raspberry Pi...");
    if (cliente.connect(IP_RPI, PUERTO)) {
      cliente.setNoDelay(true);
      Serial.println("Conectado.");
    } else {
      delay(1000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);                     // evita pausas del WiFi por ahorro de energía
  conectar();

  // 1 bloque llenándose + 2 en cola + 1 enviándose = NBUF
  colaLlenos = xQueueCreate(NBUF - 2, sizeof(int));
  xTaskCreatePinnedToCore(muestreo, "muestreo", 4096, NULL, configMAX_PRIORITIES - 1,
                          &tareaMuestreo, 1);

  // Temporizador (core 3.x): base 1 MHz -> alarma cada 1000 ticks = 1 ms
  timer = timerBegin(1000000);
  timerAttachInterrupt(timer, &onTimer);
  timerAlarm(timer, 1000, true, 0);
}

// loop() corre en el núcleo 1 con prioridad baja; el WiFi del ESP32 trabaja en el núcleo 0
void loop() {
  static uint8_t trama[12 + 2 * (4 + N)];
  int b;
  if (xQueueReceive(colaLlenos, &b, pdMS_TO_TICKS(500)) != pdTRUE) return;

  uint16_t n = N;
  trama[0] = 'E';
  trama[1] = 'M';
  memcpy(trama + 2, &bufs[b].seq, 4);
  memcpy(trama + 6, &bufs[b].t_ms, 4);
  memcpy(trama + 10, &n, 2);
  recuantizar(bufs[b].adc[0], trama + 12);
  recuantizar(bufs[b].adc[1], trama + 12 + 4 + N);

  if (!cliente.connected()) conectar();
  if (cliente.write(trama, sizeof(trama)) != sizeof(trama)) {
    Serial.println("Error al enviar; se reconecta.");
    cliente.stop();
  }
}
