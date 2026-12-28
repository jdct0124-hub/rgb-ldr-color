/*
 * ============================================================
 *  Barrido de combinaciones RGB con medición LDR (para Python)
 * ============================================================
 *
 *  Herramienta de UNA SOLA VEZ: recorre sola una grilla de
 *  combinaciones de duty en R/G/B (no los 4096^3 valores
 *  posibles, seria inviable; una grilla de LEVELS por canal),
 *  y por cada combinación imprime por Serial:
 *
 *      R,G,B,LDR
 *
 *  El script barrido_rgb_ldr.py (en esta misma carpeta) se
 *  conecta por serial, captura cada línea y arma un CSV. Con eso
 *  se puede ver cómo se comporta la luz percibida en TODA la
 *  mezcla de colores, no solo con un canal encendido a la vez.
 *
 *  Con LEVELS=6 son 6^3 = 216 combinaciones (~35 segundos).
 *  Sube LEVELS si quieres más resolución (el tiempo crece al
 *  cubo: LEVELS=9 -> 729 combinaciones, ~2 min).
 *
 *  Usa duty CRUDO (sin gamma ni PERCEP_WEIGHT): la idea es medir
 *  la respuesta real del LED, sin ninguna corrección todavía.
 *
 *  MONTAJE (igual que CalibracionPercepcionRGB.ino):
 *    LDR:  3.3V --- LDR --- GPIO34 --- 10k --- GND
 *    LED:  R->GPIO26  G->GPIO27  B->GPIO14 (ánodo común -> 3.3V)
 *
 *  Serial a 115200. No toques el puerto hasta ver "END".
 */

#include <math.h>

// ---------------- Pines LED RGB ----------------
const int PIN_LED_R = 26;
const int PIN_LED_G = 27;
const int PIN_LED_B = 14;
const bool COMMON_ANODE = true;

const int LED_PWM_FREQ = 5000;
const int LED_PWM_BITS = 12;
const int LED_DUTY_MAX = (1 << LED_PWM_BITS) - 1;
const int LED_CH_R = 0;
const int LED_CH_G = 1;
const int LED_CH_B = 2;

// ---------------- Pin de la LDR ----------------
const int PIN_LDR = 34;

// ---------------- Barrido ----------------
const int   LEVELS       = 9;    // niveles por canal -> 9^3=729 combinaciones
const int   ADC_SAMPLES  = 32;
const unsigned long SETTLE_MS = 400;  // la LDR es lenta para asentarse,
                                       // sobre todo bajando de brillo
                                       // (729 combos x ~0.81s ~ 9.8 min)

// ============================================================
void writeRaw(int channel, int duty) {
  duty = constrain(duty, 0, LED_DUTY_MAX);
  if (COMMON_ANODE) duty = LED_DUTY_MAX - duty;
  ledcWrite(channel, duty);
}

float readLdrAveraged() {
  long sum = 0;
  for (int i = 0; i < ADC_SAMPLES; i++) {
    sum += analogRead(PIN_LDR);
    delayMicroseconds(200);
  }
  return (float)sum / ADC_SAMPLES;
}

int levelToDuty(int level) {
  return (int)((long)level * LED_DUTY_MAX / (LEVELS - 1));
}

// ============================================================
//  Corre el barrido completo. Se puede llamar varias veces sin
//  reprogramar la placa: cada vez que Python manda "START".
// ============================================================
void runSweep() {
  long total = (long)LEVELS * LEVELS * LEVELS;
  Serial.printf("# Barrido RGB x LDR: %ld combinaciones, LEVELS=%d\n", total, LEVELS);
  Serial.println("R,G,B,LDR,BASE");

  for (int ri = 0; ri < LEVELS; ri++) {
    int rDuty = levelToDuty(ri);
    for (int gi = 0; gi < LEVELS; gi++) {
      int gDuty = levelToDuty(gi);
      for (int bi = 0; bi < LEVELS; bi++) {
        int bDuty = levelToDuty(bi);

        // Medición diferencial: apaga, mide "ambiente" justo antes
        // de esta combinación, enciende, mide de nuevo. Así cada
        // fila se resta contra su propio ambiente reciente, en vez
        // de un solo ambiente medido al principio del barrido (que
        // no sirve si la luz del cuarto cambia durante los minutos
        // que dura el barrido, o si la LDR "recuerda" el brillo del
        // combo anterior).
        writeRaw(LED_CH_R, 0);
        writeRaw(LED_CH_G, 0);
        writeRaw(LED_CH_B, 0);
        delay(SETTLE_MS);
        float base = readLdrAveraged();

        writeRaw(LED_CH_R, rDuty);
        writeRaw(LED_CH_G, gDuty);
        writeRaw(LED_CH_B, bDuty);
        delay(SETTLE_MS);
        float on = readLdrAveraged();

        float delta = on - base;
        if (delta < 0) delta = 0;
        Serial.printf("%d,%d,%d,%.1f,%.1f\n", rDuty, gDuty, bDuty, delta, base);
      }
    }
  }

  writeRaw(LED_CH_R, 0);
  writeRaw(LED_CH_G, 0);
  writeRaw(LED_CH_B, 0);
  Serial.println("END");
}

// ============================================================
//  Prueba aislada de UN canal: lo parpadea encendido/apagado y
//  va imprimiendo cada lectura con su estado, para ver a simple
//  vista si la LDR sigue el parpadeo (hardware bien) o si la
//  lectura no tiene nada que ver (cable suelto / LDR mal puesta).
// ============================================================
void testChannel(int channel, const char* name) {
  Serial.printf("# Prueba de canal %s: 16 parpadeos\n", name);
  Serial.println("TEST,ON,LDR");
  for (int i = 0; i < 16; i++) {
    bool on = (i % 2) == 0;
    writeRaw(channel, on ? LED_DUTY_MAX : 0);
    delay(400);
    float v = readLdrAveraged();
    Serial.printf("TEST,%d,%.1f\n", on ? 1 : 0, v);
  }
  writeRaw(channel, 0);
  Serial.println("TESTEND");
}

// ============================================================
void setup() {
  Serial.begin(115200);
  delay(500);

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_LDR, ADC_11db);

  ledcSetup(LED_CH_R, LED_PWM_FREQ, LED_PWM_BITS);
  ledcSetup(LED_CH_G, LED_PWM_FREQ, LED_PWM_BITS);
  ledcSetup(LED_CH_B, LED_PWM_FREQ, LED_PWM_BITS);
  ledcAttachPin(PIN_LED_R, LED_CH_R);
  ledcAttachPin(PIN_LED_G, LED_CH_G);
  ledcAttachPin(PIN_LED_B, LED_CH_B);

  Serial.println("READY");
}

void loop() {
  // Espera a que Python mande la orden de arrancar. Así el barrido
  // solo corre cuando el script ya está listo para capturarlo, y
  // se puede repetir sin volver a subir el sketch.
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();
    if (cmd == "START") {
      runSweep();
      Serial.println("READY");
    } else if (cmd == "TESTR") {
      testChannel(LED_CH_R, "ROJO");
      Serial.println("READY");
    } else if (cmd == "TESTG") {
      testChannel(LED_CH_G, "VERDE");
      Serial.println("READY");
    } else if (cmd == "TESTB") {
      testChannel(LED_CH_B, "AZUL");
      Serial.println("READY");
    }
  }
}
