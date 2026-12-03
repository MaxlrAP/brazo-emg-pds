// Parámetros de la señal
const int pinEMG = 34;
const int frecuenciaHz = 1000;
const int tiempoSegundos = 5;
const int totalMuestras = frecuenciaHz * tiempoSegundos; // 5000 muestras

// Vector para almacenar las muestras (10 KB de RAM)
uint16_t vectorMuestras[totalMuestras];

int indice = 0;
bool capturando = false;

// La interrupción solo avisa "ya pasó 1 ms"; la lectura del ADC se hace en loop(),
// porque analogRead() no es seguro dentro de una interrupción en el core 3.x.
volatile bool tomarMuestra = false;

hw_timer_t * timer = NULL;

// 1. Rutina de Servicio de Interrupción (ISR): se ejecuta cada 1 ms
void IRAM_ATTR onTimer() {
  tomarMuestra = true;
}

void setup() {
  Serial.begin(115200);

  // Configuración del ADC
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);

  // 2. Temporizador (ESP32 Core 3.x): base 1 MHz -> 1 tick = 1 us; alarma cada 1000 ticks = 1 ms
  timer = timerBegin(1000000);
  timerAttachInterrupt(timer, &onTimer);
  timerAlarm(timer, 1000, true, 0);

  Serial.println("ESP32 Listo. Escribe 'I' en el monitor serie para iniciar la captura...");
}

void loop() {
  // 3. Esperamos el comando para iniciar (desde MATLAB o el Monitor Serie)
  if (!capturando && Serial.available() > 0) {
    char comando = Serial.read();
    if (comando == 'I' || comando == 'i') {
      Serial.println("Iniciando captura de 5 segundos...");
      indice = 0;
      tomarMuestra = false;
      capturando = true;
    }
  }

  // 4. Cada vez que el temporizador avisa, se toma una muestra
  if (capturando && tomarMuestra) {
    tomarMuestra = false;
    vectorMuestras[indice] = analogRead(pinEMG);
    indice++;

    // 5. Al completar las 5000 muestras, se envía todo
    if (indice >= totalMuestras) {
      capturando = false;
      Serial.println("--- Inicio de Datos ---");
      for (int i = 0; i < totalMuestras; i++) {
        Serial.println(vectorMuestras[i]);
      }
      Serial.println("--- Fin de Datos ---");
      Serial.println("Captura enviada. Escribe 'I' para realizar una nueva captura.");
    }
  }
}
