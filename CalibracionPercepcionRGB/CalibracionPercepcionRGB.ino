/*
 * ============================================================
 *  Calibración de brillo PERCIBIDO del LED RGB con una LDR
 * ============================================================
 *
 *  Herramienta de UNA SOLA VEZ (no es el programa final): enciende
 *  cada canal del LED (R, G, B) a fondo por turnos, mide con una
 *  LDR cuánta luz sale de verdad, y calcula el PERCEP_WEIGHT_R/G/B
 *  correcto para pegar en PotenciaRapidaRGB_FFT.ino, en vez de
 *  los valores adivinados a ojo.
 *
 *  Por qué una LDR sirve para esto: una LDR común (CdS, ej.
 *  GL5528/GL5516) tiene una curva de sensibilidad espectral que se
 *  parece bastante a la del ojo humano (pico ~540nm, cerca del
 *  pico de la visión fotópica ~555nm). No da lux calibrados sin
 *  un luxómetro de referencia, pero para COMPARAR entre sí los 3
 *  canales del MISMO LED (que es lo que necesitamos) la lectura
 *  relativa es más que suficiente.
 *
 *  MONTAJE (divisor de voltaje):
 *    3.3V --- LDR --- [PIN_LDR, GPIO34] --- R_FIJA (10k) --- GND
 *
 *  Pon la LDR pegada al LED (con un tubo/pajita alrededor para
 *  taparle luz ambiente si puedes) y NO LA MUEVAS entre medición
 *  y medición: solo así la comparación entre canales es justa.
 *  Evita cambios de luz ambiente (ventanas, otras luces) mientras
 *  calibra: se resta un valor base, pero si la luz ambiente
 *  fluctúa durante la prueba el resultado se ensucia.
 *
 *  Conexiones LED RGB (igual que PotenciaRapidaRGB_FFT.ino):
 *    R->GPIO26  G->GPIO27  B->GPIO14 (ánodo común -> 3.3V)
 *
 *  Esta herramienta SÍ usa Serial (115200): ábrelo para ver los
 *  resultados y los PERCEP_WEIGHT_* ya calculados.
 */

#include <math.h>

// ---------------- Pines LED RGB (igual que el sketch principal) ----------------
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
const int PIN_LDR = 34;   // ADC1, libre (no lo usan ni el mic ni el LED)

// ---------------- Medición ----------------
const int   ADC_SAMPLES     = 64;    // promediado para quitar ruido
const unsigned long SETTLE_MS = 200; // tiempo de asentamiento de la LDR
const unsigned long REPEAT_MS = 5000; // repite la medición cada 5s

// ============================================================
void setChannel(int channel, bool on) {
  int duty = on ? LED_DUTY_MAX : 0;
  if (COMMON_ANODE) duty = LED_DUTY_MAX - duty;
  ledcWrite(channel, duty);
}

// ============================================================
//  Promedia ADC_SAMPLES lecturas del ADC para reducir ruido.
// ============================================================
float readLdrAveraged() {
  long sum = 0;
  for (int i = 0; i < ADC_SAMPLES; i++) {
    sum += analogRead(PIN_LDR);
    delayMicroseconds(200);
  }
  return (float)sum / ADC_SAMPLES;
}

// ============================================================
//  Enciende solo un canal, espera a que la LDR se asiente, mide,
//  y vuelve a apagar. Devuelve la lectura ya con el canal listo.
// ============================================================
float measureChannel(int channel) {
  setChannel(channel, true);
  delay(SETTLE_MS);
  float reading = readLdrAveraged();
  setChannel(channel, false);
  return reading;
}

// ============================================================
//  Corre el ciclo completo: base (todo apagado), R, G, B, y
//  calcula + imprime los PERCEP_WEIGHT_* recomendados.
// ============================================================
void runCalibrationCycle() {
  setChannel(LED_CH_R, false);
  setChannel(LED_CH_G, false);
  setChannel(LED_CH_B, false);
  delay(SETTLE_MS);
  float base = readLdrAveraged();

  float raw[3];
  raw[0] = measureChannel(LED_CH_R);
  delay(SETTLE_MS);
  raw[1] = measureChannel(LED_CH_G);
  delay(SETTLE_MS);
  raw[2] = measureChannel(LED_CH_B);

  // Contribución real de cada canal, quitando la luz ambiente
  float delta[3];
  const char* names[3] = {"ROJO ", "VERDE", "AZUL "};
  for (int i = 0; i < 3; i++) {
    delta[i] = raw[i] - base;
    if (delta[i] < 0) delta[i] = 0;
  }

  Serial.println();
  Serial.println("=== Medición LDR ===");
  Serial.printf("Base (todo apagado): %.1f\n", base);
  for (int i = 0; i < 3; i++) {
    Serial.printf("%s -> ADC %.1f  (delta %.1f)\n", names[i], raw[i], delta[i]);
  }

  // El canal más débil manda (peso 1.0); los demás se recortan
  // para igualarlo. Si algún canal dio delta ~0, se avisa en vez
  // de dividir entre cero (probable cable suelto o LDR mal puesta).
  float minDelta = fminf(delta[0], fminf(delta[1], delta[2]));

  Serial.println("--- PERCEP_WEIGHT recomendados ---");
  if (minDelta < 1.0f) {
    Serial.println("Un canal casi no movió la LDR. Revisa cableado/posición");
    Serial.println("de la LDR antes de confiar en estos números.");
  }
  float weight[3];
  for (int i = 0; i < 3; i++) {
    weight[i] = (delta[i] > 1.0f) ? (minDelta / delta[i]) : 1.0f;
  }
  Serial.printf("const float PERCEP_WEIGHT_R = %.2ff;\n", weight[0]);
  Serial.printf("const float PERCEP_WEIGHT_G = %.2ff;\n", weight[1]);
  Serial.printf("const float PERCEP_WEIGHT_B = %.2ff;\n", weight[2]);
  Serial.println("(pega estas 3 líneas en PotenciaRapidaRGB_FFT.ino)");
}

// ============================================================
void setup() {
  Serial.begin(115200);
  delay(500);

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_LDR, ADC_11db);  // rango completo 0-3.3V

  ledcSetup(LED_CH_R, LED_PWM_FREQ, LED_PWM_BITS);
  ledcSetup(LED_CH_G, LED_PWM_FREQ, LED_PWM_BITS);
  ledcSetup(LED_CH_B, LED_PWM_FREQ, LED_PWM_BITS);
  ledcAttachPin(PIN_LED_R, LED_CH_R);
  ledcAttachPin(PIN_LED_G, LED_CH_G);
  ledcAttachPin(PIN_LED_B, LED_CH_B);

  Serial.println("\n=== Calibración de brillo percibido (LDR) ===");
  Serial.println("Pega la LDR frente al LED, sin moverla entre medidas.");
}

void loop() {
  runCalibrationCycle();
  delay(REPEAT_MS);
}
