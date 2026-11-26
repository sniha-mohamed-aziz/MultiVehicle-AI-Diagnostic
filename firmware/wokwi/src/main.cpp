/*
 * AutoDiag Pro - ESP32 Virtual ECU (Wokwi / PlatformIO / Arduino framework)
 *
 * SIMULATION ONLY: nothing here talks to a vehicle or implements real OBD-II/CAN. The firmware runs a physical model
 * of an engine (ecu_model.cpp) and prints one JSON line per sample on the serial port (115200 8N1). A local gateway
 * (scripts/ecu_gateway.py) forwards those lines to the AutoDiag Pro backend. Lines starting with '#' are human text.
 */
#include <Arduino.h>

#include "config.h"
#include "ecu_model.h"

using namespace vecu;

static Ecu ecu(0xA5F00D01u);
static CliContext cli = {VECU_REPORT_MS, true, 0, false, false};

static char lineBuf[64];
static size_t lineLen = 0;
static uint32_t lastPhysMs = 0, nextReportMs = 0, seq = 0;

struct Button { uint8_t pin; bool stable; bool raw; uint32_t changedMs; };
static Button btns[4] = {{PIN_BTN_START, true, true, 0}, {PIN_BTN_MODE, true, true, 0},
                         {PIN_BTN_FAULT_SEL, true, true, 0}, {PIN_BTN_FAULT_TOG, true, true, 0}};

static float pedalSmooth = -1, ambientSmooth = -1;
static int pedalBase = -1, ambientBase = -1;
static bool pedalActive = false, ambientActive = false;

static void say(const char* s) { Serial.print(s); }

static void printCommand(const char* cmd) {
  char reply[512];
  handleCommand(ecu, cli, cmd, reply, sizeof reply);
  say(reply);
}

static void emitSample() {
  char json[900];
  size_t n = toJson(ecu, seq++, millis(), VECU_DEVICE_ID, json, sizeof json);
  if (n) Serial.println(json);
}

static bool pressed(Button& b, uint32_t now) {            // debounced falling edge (button pulls the pin to GND)
  bool raw = digitalRead(b.pin) != 0;
  if (raw != b.raw) { b.raw = raw; b.changedMs = now; }
  if (now - b.changedMs > 30 && raw != b.stable) { b.stable = raw; return !raw; }
  return false;
}

static void handleButtons(uint32_t now) {
  if (pressed(btns[0], now)) printCommand(ecu.state() == ST_OFF ? "start" : "stop");
  if (pressed(btns[1], now)) {
    static const char* order[] = {"mode idle", "mode accel", "mode cruise", "mode decel", "mode hot", "mode auto"};
    static uint8_t idx = 5;
    idx = (uint8_t)((idx + 1) % 6);
    printCommand(order[idx]);
  }
  if (pressed(btns[2], now)) {
    cli.selectedFault = (uint8_t)((cli.selectedFault + 1) % F_COUNT);
    char m[96];
    snprintf(m, sizeof m, "# selected fault %s (%s)\n", faultInfo(cli.selectedFault).code, ecu.faultActive(cli.selectedFault) ? "ON" : "off");
    say(m);
  }
  if (pressed(btns[3], now)) {
    char m[64];
    snprintf(m, sizeof m, "fault %s %s", faultInfo(cli.selectedFault).code, ecu.faultActive(cli.selectedFault) ? "off" : "on");
    printCommand(m);
  }
}

static void handleAnalog() {
  int p = analogRead(PIN_POT_PEDAL), a = analogRead(PIN_POT_AMBIENT);
  if (pedalBase < 0) { pedalBase = p; ambientBase = a; pedalSmooth = (float)p; ambientSmooth = (float)a; }
  pedalSmooth += 0.3f * ((float)p - pedalSmooth);
  ambientSmooth += 0.3f * ((float)a - ambientSmooth);
  // A knob only takes control once it has been moved, so the demo drive cycle runs untouched at boot.
  if (!pedalActive && abs((int)pedalSmooth - pedalBase) > POT_ACTIVE_DELTA) pedalActive = true;
  if (pedalActive) ecu.setPedalOverride(100.0f * pedalSmooth / ADC_MAX);
  if (!ambientActive && abs((int)ambientSmooth - ambientBase) > POT_ACTIVE_DELTA) ambientActive = true;
  if (ambientActive) ecu.setAmbient(-10.0f + 60.0f * ambientSmooth / ADC_MAX);
}

static void handleSerial() {
  while (Serial.available() > 0) {
    int c = Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      lineBuf[lineLen] = 0;
      if (lineLen) {
        if (lineBuf[0] != '{') printCommand(lineBuf);
        if (cli.releaseInputs) { cli.releaseInputs = false; pedalActive = false; }   // `throttle auto` / `mode ...` hand the pedal back
        if (cli.snapshot) { cli.snapshot = false; emitSample(); }
      }
      lineLen = 0;
    } else if (lineLen < sizeof(lineBuf) - 1) {
      lineBuf[lineLen++] = (char)c;
    } else {
      lineLen = 0;   // over-long line: drop it
    }
  }
}

void setup() {
  Serial.begin(VECU_SERIAL_BAUD);
  for (auto& b : btns) pinMode(b.pin, INPUT_PULLUP);
  pinMode(PIN_LED_RUN, OUTPUT);
  pinMode(PIN_LED_MIL, OUTPUT);
  pinMode(PIN_LED_FAULT, OUTPUT);
  pinMode(PIN_POT_PEDAL, INPUT);
  pinMode(PIN_POT_AMBIENT, INPUT);
  delay(200);
  say("# AutoDiag Pro Virtual ECU v" "1" " - SIMULATION ONLY (not a vehicle, not real OBD-II)\n");
  say("# device=" VECU_DEVICE_ID " baud=115200. Type `help`. Engine is OFF: press START or send `start`.\n");
  lastPhysMs = nextReportMs = millis();
}

void loop() {
  uint32_t now = millis();
  handleSerial();
  handleButtons(now);

  uint8_t guard = 0;
  while ((uint32_t)(now - lastPhysMs) >= VECU_PHYSICS_MS && guard++ < 6) {   // catch up, but never spiral
    lastPhysMs += VECU_PHYSICS_MS;
    ecu.step(VECU_PHYSICS_MS / 1000.0f);
    handleAnalog();
  }
  if (guard >= 6) lastPhysMs = now;

  if (cli.streaming && (int32_t)(now - nextReportMs) >= 0) {
    nextReportMs = now + cli.reportMs;
    emitSample();
  }

  digitalWrite(PIN_LED_RUN, ecu.state() >= ST_IDLE ? HIGH : LOW);
  bool blink = (now / 400) % 2 == 0;
  digitalWrite(PIN_LED_MIL, ecu.mil() || (ecu.pendingMask() && blink) ? HIGH : LOW);
  digitalWrite(PIN_LED_FAULT, ecu.faultMask() ? HIGH : LOW);
  delay(1);
}
