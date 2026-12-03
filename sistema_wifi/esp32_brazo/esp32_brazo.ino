// ESP32 del BRAZO: recibe por WiFi (socket TCP, cliente) los ángulos objetivo que calcula
// el servidor y mueve 4 motores paso a paso (NEMA 17 + driver A4988) con rampa de
// aceleración. Devuelve la posición real al servidor cada 200 ms.
//
// Conexiones (un A4988 por motor; MS1, MS2, MS3 a 3V3 = 1/16 de paso; RESET unido a SLEEP):
//   Motor      STEP     DIR
//   base (giro del hombro)   GPIO25   GPIO26
//   hombro (elevación)       GPIO27   GPIO14
//   codo                     GPIO16   GPIO17
//   mano / pinza             GPIO18   GPIO19
//   EN de los 4 drivers -> GPIO23 (LOW = motores habilitados)
//   VMOT = 12 V (con condensador de 100 uF), VDD = 3V3, GND común con el ESP32.
//   Ajustar la corriente de cada A4988 con su potenciómetro antes de conectar el motor.
//
// Mensajes del servidor (una línea cada uno):
//   M <base> <hombro> <codo> <pinza>   ángulos objetivo en grados
//   E 0 | E 1                          deshabilita / habilita los drivers
//   H                                  la posición actual pasa a ser la pose de inicio
// Respuesta: P <base> <hombro> <codo> <pinza>  (grados, cada 200 ms)
// Las mismas órdenes se pueden escribir en el Monitor Serie (115200) para probar sin WiFi.
//
// IMPORTANTE: el ESP32 no sabe dónde está el brazo al encender (no hay finales de carrera).
// Antes de alimentarlo, colocar el brazo a mano en la POSE DE INICIO
// (brazo colgando recto hacia abajo, giro al centro y mano abierta: todo en 0°).
//
// Placa: "ESP32 Dev Module", core de Arduino-ESP32 3.x.

#include <WiFi.h>
#include <WiFiUdp.h>
#include "soc/gpio_reg.h"

// ---------------- red ----------------
const char* SSID = "PDS";
const char* CLAVE = "pds12345";
IPAddress IP_FIJA(0, 0, 0, 0);            // 0.0.0.0 = buscar el servidor por el aviso UDP
const uint16_t PUERTO_AVISO = 5005;

// ---------------- motores ----------------
const int NM = 4;
const uint8_t PIN_STEP[NM] = {25, 27, 16, 18};
const uint8_t PIN_DIR[NM]  = {26, 14, 17, 19};
const uint8_t PIN_EN = 23;
DRAM_ATTR const bool INVERTIR[NM] = {false, false, false, false};   // si un motor gira al revés, poner true

const float PASOS_VUELTA = 200;            // NEMA 17: 1,8° por paso
const float MICROPASOS = 16;               // MS1-MS3 en alto
const float RELACION[NM] = {1, 1, 1, 1};   // vueltas del motor por vuelta de la articulación
const float LIM_MIN[NM] = {-90, 0, 0, 0};  // grados (iguales a servidor/brazo.py)
const float LIM_MAX[NM] = {90, 90, 130, 60};
const float POS_INICIO[NM] = {0, 0, 0, 0};     // colgando recto, mano abierta
const float VEL_MAX[NM] = {60, 45, 45, 90};      // grados/s
const float ACEL[NM] = {120, 90, 90, 180};       // grados/s^2
const uint32_t F_TICK = 20000;                   // interrupción de pasos: 20 kHz (50 us)

float pasosPorGrado[NM];

// variables compartidas con la interrupción
volatile int32_t pos[NM];          // posición actual en pasos
volatile int32_t objetivo[NM];     // posición objetivo en pasos
volatile int32_t vel[NM];          // velocidad en pasos/s (con signo)
DRAM_ATTR uint32_t mascStep[NM], mascDir[NM], mascTodosStep = 0;
DRAM_ATTR uint32_t acum[NM];
DRAM_ATTR bool dirAdelante[NM];
float velF[NM];                    // velocidad con decimales (para la rampa)

hw_timer_t* timer = NULL;
WiFiClient cliente;
WiFiUDP udp;
uint32_t tUltimoMensaje = 0;
bool habilitado = true;

// Cada 50 us: genera los pulsos STEP (método DDA: acumula la velocidad y da un paso
// cada vez que el acumulador llega a F_TICK). Los pulsos duran 50 us (A4988 pide >1 us).
void IRAM_ATTR onTick() {
  REG_WRITE(GPIO_OUT_W1TC_REG, mascTodosStep);          // baja todos los STEP
  for (int i = 0; i < NM; i++) {
    int32_t v = vel[i];
    if (v == 0) continue;
    bool adelante = v > 0;
    if (adelante != dirAdelante[i]) {                     // primero cambia DIR, paso en el siguiente tick
      dirAdelante[i] = adelante;
      REG_WRITE((adelante != INVERTIR[i]) ? GPIO_OUT_W1TS_REG : GPIO_OUT_W1TC_REG, mascDir[i]);
      continue;
    }
    if (adelante ? pos[i] >= objetivo[i] : pos[i] <= objetivo[i]) continue;   // nunca se pasa
    acum[i] += adelante ? v : -v;
    if (acum[i] >= F_TICK) {
      acum[i] -= F_TICK;
      REG_WRITE(GPIO_OUT_W1TS_REG, mascStep[i]);
      pos[i] += adelante ? 1 : -1;
    }
  }
}

// Cada 1 ms: rampa trapezoidal. La velocidad sube con ACEL hasta VEL_MAX y empieza a
// frenar cuando la distancia que falta es la justa para detenerse (v^2 = 2·a·d).
void actualizarVelocidades(float dt) {
  for (int i = 0; i < NM; i++) {
    float d = objetivo[i] - pos[i];                         // pasos que faltan
    float a = ACEL[i] * pasosPorGrado[i];
    float vmax = VEL_MAX[i] * pasosPorGrado[i];
    float vfreno = sqrtf(2 * a * fabsf(d));
    float vdeseada = (d > 0 ? 1 : -1) * min(vmax, vfreno);
    if (fabsf(d) < 1) vdeseada = 0;
    if (velF[i] < vdeseada) velF[i] = min(vdeseada, velF[i] + a * dt);
    else velF[i] = max(vdeseada, velF[i] - a * dt);
    if (fabsf(d) < 1 && fabsf(velF[i]) < a * 0.01f) velF[i] = 0;
    // si la velocidad aún va "al revés" (cambio de objetivo), frena antes de invertir
    vel[i] = (int32_t)velF[i];
  }
}

int32_t gradosAPasos(int i, float g) {
  g = constrain(g, LIM_MIN[i], LIM_MAX[i]);
  return lroundf(g * pasosPorGrado[i]);
}

void habilitar(bool on) {
  habilitado = on;
  digitalWrite(PIN_EN, on ? LOW : HIGH);
}

void procesarLinea(char* l, Print& resp) {
  float g[NM];
  if (l[0] == 'M' && sscanf(l + 1, "%f %f %f %f", &g[0], &g[1], &g[2], &g[3]) == 4) {
    for (int i = 0; i < NM; i++) objetivo[i] = gradosAPasos(i, g[i]);
    tUltimoMensaje = millis();
  } else if (l[0] == 'E') {
    habilitar(atoi(l + 1) != 0);
  } else if (l[0] == 'H') {
    for (int i = 0; i < NM; i++) {
      velF[i] = 0; vel[i] = 0;
      pos[i] = gradosAPasos(i, POS_INICIO[i]);
      objetivo[i] = pos[i];
    }
    resp.println("Posición actual = inicio");
  }
}

void enviarPosicion(Print& p) {
  char txt[64];
  snprintf(txt, sizeof(txt), "P %.1f %.1f %.1f %.1f\n", pos[0] / pasosPorGrado[0],
           pos[1] / pasosPorGrado[1], pos[2] / pasosPorGrado[2], pos[3] / pasosPorGrado[3]);
  p.print(txt);
}

// --- red: busca el servidor y se conecta (no bloquea a los motores mucho tiempo) ---
IPAddress ipServidor;
uint16_t puertoBrazo = 5001;
uint32_t tIntento = 0;

void atenderRed() {
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - tIntento > 5000) {
      tIntento = millis();
      Serial.println("Conectando al WiFi...");
      WiFi.disconnect();
      WiFi.begin(SSID, CLAVE);
    }
    return;
  }
  static bool udpListo = false;
  if (!udpListo) {
    udp.begin(PUERTO_AVISO);
    udpListo = true;
    Serial.print("IP del ESP32 del brazo: ");
    Serial.println(WiFi.localIP());
  }
  if (cliente.connected()) return;

  bool hay = false;
  if (IP_FIJA[0] != 0) {
    ipServidor = IP_FIJA;
    hay = true;
  } else if (udp.parsePacket() > 0) {
    char txt[40] = {0};
    udp.read(txt, sizeof(txt) - 1);
    int ps, pb;
    if (sscanf(txt, "EMGSRV %d %d", &ps, &pb) == 2) {
      ipServidor = udp.remoteIP();
      puertoBrazo = pb;
      hay = true;
    }
  }
  if (hay && millis() - tIntento > 1000) {
    tIntento = millis();
    if (cliente.connect(ipServidor, puertoBrazo, 1000)) {
      cliente.setNoDelay(true);
      Serial.print("Conectado al servidor ");
      Serial.println(ipServidor);
      tUltimoMensaje = millis();
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_EN, OUTPUT);
  for (int i = 0; i < NM; i++) {
    pinMode(PIN_STEP[i], OUTPUT);
    pinMode(PIN_DIR[i], OUTPUT);
    digitalWrite(PIN_STEP[i], LOW);
    digitalWrite(PIN_DIR[i], INVERTIR[i] ? LOW : HIGH);
    dirAdelante[i] = true;
    mascStep[i] = 1UL << PIN_STEP[i];
    mascDir[i] = 1UL << PIN_DIR[i];
    mascTodosStep |= mascStep[i];
    pasosPorGrado[i] = PASOS_VUELTA * MICROPASOS * RELACION[i] / 360.0f;
    pos[i] = gradosAPasos(i, POS_INICIO[i]);     // se asume que el brazo arranca en inicio
    objetivo[i] = pos[i];
    vel[i] = 0;
    velF[i] = 0;
    acum[i] = 0;
  }
  habilitar(true);

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  WiFi.begin(SSID, CLAVE);
  tIntento = millis();

  timer = timerBegin(1000000);                 // 1 MHz
  timerAttachInterrupt(timer, &onTick);
  timerAlarm(timer, 1000000 / F_TICK, true, 0); // cada 50 us
  Serial.println("Brazo listo. Órdenes: M b h c p | E 0/1 | H");
}

void loop() {
  static uint32_t tCtrl = micros(), tPos = 0;
  static char lineaRed[64], lineaSer[64];
  static int nRed = 0, nSer = 0;

  uint32_t ahora = micros();
  if (ahora - tCtrl >= 1000) {
    actualizarVelocidades((ahora - tCtrl) * 1e-6f);
    tCtrl = ahora;
  }

  atenderRed();
  while (cliente.connected() && cliente.available()) {
    char c = cliente.read();
    if (c == '\n' || nRed == sizeof(lineaRed) - 1) { lineaRed[nRed] = 0; procesarLinea(lineaRed, cliente); nRed = 0; }
    else if (c != '\r') lineaRed[nRed++] = c;
  }
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || nSer == sizeof(lineaSer) - 1) { lineaSer[nSer] = 0; procesarLinea(lineaSer, Serial); nSer = 0; }
    else if (c != '\r') lineaSer[nSer++] = c;
  }

  // seguridad: si el servidor deja de hablar más de 2,5 s, el brazo se detiene donde está
  if (cliente.connected() && millis() - tUltimoMensaje > 2500) {
    for (int i = 0; i < NM; i++) objetivo[i] = pos[i];
  }

  if (millis() - tPos >= 200) {
    tPos = millis();
    if (cliente.connected()) enviarPosicion(cliente);
  }
}
