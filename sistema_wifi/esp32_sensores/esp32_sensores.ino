// ESP32 de SENSORES: lee los 2 MyoWare 2.0 (salida RAW) a 1 kHz y los envía por WiFi
// (socket TCP, cliente) al servidor, que puede ser una laptop o una Raspberry Pi.
//
//   MyoWare 1 (flexores)  RAW -> GPIO34      +  -> 3V3      -  -> GND
//   MyoWare 2 (extensores) RAW -> GPIO35     +  -> 3V3      -  -> GND
//   (GPIO34/35 son del ADC1, que sigue funcionando con el WiFi encendido)
//
// Cómo encuentra al servidor: el servidor avisa por UDP broadcast (puerto 5005) cada
// segundo "EMGSRV 5000 5001". El ESP32 escucha ese aviso y se conecta a esa IP, así
// no hay que cambiar el código si se usa la laptop o la Raspberry Pi.
// Si la red bloquea el broadcast, poner la IP del servidor en IP_FIJA.
//
// Trama cada 200 ms (ver servidor/protocolo.py):
//   USAR_RQ = 1 -> trama 'EM' de 420 bytes con recuantización por bloques (6 bits + factor)
//   USAR_RQ = 0 -> trama 'ER' de 812 bytes con las muestras de 12 bits completas
//
// Placa: "ESP32 Dev Module", core de Arduino-ESP32 3.x (timerBegin(1000000)).
// SEGURIDAD: con electrodos puestos, alimentar el ESP32 y los MyoWare SOLO con batería
// (no con el USB de una laptop enchufada a la red eléctrica).

#include <WiFi.h>
#include <WiFiUdp.h>

// ---------------- configuración ----------------
const char* SSID = "TU_RED_WIFI";                       // red WiFi (2,4 GHz)
const char* CLAVE = "TU_CLAVE";               // cambiar por la clave real
IPAddress IP_FIJA(0, 0, 0, 0);            // 0.0.0.0 = usar el aviso UDP
const uint16_t PUERTO_SENSORES = 5000;
const uint16_t PUERTO_AVISO = 5005;
#define USAR_RQ 1

// ---------------- muestreo ----------------
const int PIN_CH[2] = {34, 35};
const int N = 200;                // muestras por bloque (200 ms a 1 kHz)
const int NBUF = 6;               // bloques en memoria (1,2 s de margen si el WiFi se demora)
const int PIN_LED = 2;            // LED de la placa: encendido = conectado al servidor

// ---------------- recuantización (igual que recuantizacion_emg.m) ----------------
const float FACTOR = 2047.0;      // 2^12/2 - 1
const int QP = 31;                // 6 bits por muestra
const int QFE = 63;               // 6 bits de factor de escala
const float FE_MAX = 2.0;

struct Bloque {
  uint32_t seq;
  uint32_t t_ms;
  uint16_t adc[2][N];
};

Bloque bufs[NBUF];
QueueHandle_t colaLlenos;
hw_timer_t* timer = NULL;
TaskHandle_t tareaMuestreo;
WiFiClient cliente;
WiFiUDP udp;
IPAddress ipServidor;
uint16_t puertoServidor = PUERTO_SENSORES;

// La interrupción solo despierta a la tarea de muestreo (analogRead no va en la ISR)
void IRAM_ATTR onTimer() {
  BaseType_t despertar = pdFALSE;
  vTaskNotifyGiveFromISR(tareaMuestreo, &despertar);
  portYIELD_FROM_ISR(despertar);
}

// Toma una muestra de cada canal cada 1 ms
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
      // aumentando y el servidor cuenta el hueco como "tramas perdidas"
      if (xQueueSend(colaLlenos, &b, 0) == pdTRUE) b = (b + 1) % NBUF;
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

void conectarWifi() {
  if (WiFi.status() == WL_CONNECTED) return;
  digitalWrite(PIN_LED, LOW);
  WiFi.begin(SSID, CLAVE);
  Serial.print("Conectando a la red ");
  Serial.print(SSID);
  while (WiFi.status() != WL_CONNECTED) { delay(300); Serial.print("."); }
  Serial.print("\nIP del ESP32 de sensores: ");
  Serial.println(WiFi.localIP());
  udp.begin(PUERTO_AVISO);
}

// Espera el aviso "EMGSRV 5000 5001" del servidor (o usa IP_FIJA)
bool buscarServidor() {
  if (IP_FIJA[0] != 0) { ipServidor = IP_FIJA; return true; }
  Serial.println("Buscando al servidor (aviso UDP)...");
  uint32_t t0 = millis();
  while (millis() - t0 < 3000) {
    int n = udp.parsePacket();
    if (n > 0) {
      char txt[40] = {0};
      udp.read(txt, sizeof(txt) - 1);
      int ps = 0, pb = 0;
      if (sscanf(txt, "EMGSRV %d %d", &ps, &pb) == 2) {
        ipServidor = udp.remoteIP();
        puertoServidor = ps;
        Serial.print("Servidor encontrado en ");
        Serial.println(ipServidor);
        return true;
      }
    }
    delay(20);
  }
  return false;
}

void conectarServidor() {
  while (!cliente.connected()) {
    conectarWifi();
    if (!buscarServidor()) continue;
    if (cliente.connect(ipServidor, puertoServidor, 2000)) {
      cliente.setNoDelay(true);
      Serial.println("Conectado al servidor. Enviando EMG...");
      digitalWrite(PIN_LED, HIGH);
      xQueueReset(colaLlenos);      // descarta lo acumulado mientras no había conexión
    } else {
      Serial.println("No se pudo conectar; reintentando.");
      delay(500);
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);   // rango completo 0-3,3 V
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);             // sin ahorro de energía: evita pausas de 100 ms

  colaLlenos = xQueueCreate(NBUF - 2, sizeof(int));
  xTaskCreatePinnedToCore(muestreo, "muestreo", 4096, NULL, configMAX_PRIORITIES - 1,
                          &tareaMuestreo, 1);
  conectarServidor();

  // Temporizador (core 3.x): base 1 MHz -> alarma cada 1000 ticks = 1 ms
  timer = timerBegin(1000000);
  timerAttachInterrupt(timer, &onTimer);
  timerAlarm(timer, 1000, true, 0);
}

void loop() {
#if USAR_RQ
  static uint8_t trama[12 + 2 * (4 + N)];          // 420 bytes
#else
  static uint8_t trama[12 + 2 * 2 * N];            // 812 bytes
#endif
  int b;
  if (!cliente.connected()) {
    digitalWrite(PIN_LED, LOW);
    Serial.println("Se perdió la conexión con el servidor.");
    cliente.stop();
    conectarServidor();
  }
  if (xQueueReceive(colaLlenos, &b, pdMS_TO_TICKS(500)) != pdTRUE) return;

  uint16_t n = N;
  trama[0] = 'E';
#if USAR_RQ
  trama[1] = 'M';
#else
  trama[1] = 'R';
#endif
  memcpy(trama + 2, &bufs[b].seq, 4);
  memcpy(trama + 6, &bufs[b].t_ms, 4);
  memcpy(trama + 10, &n, 2);
#if USAR_RQ
  recuantizar(bufs[b].adc[0], trama + 12);
  recuantizar(bufs[b].adc[1], trama + 12 + 4 + N);
#else
  memcpy(trama + 12, bufs[b].adc, sizeof(bufs[b].adc));   // [canal][muestra], little-endian
#endif

  if (cliente.write(trama, sizeof(trama)) != sizeof(trama)) {
    Serial.println("Error al enviar; se reconecta.");
    cliente.stop();
  }
}
