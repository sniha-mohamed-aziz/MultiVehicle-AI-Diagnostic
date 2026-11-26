// Host harness around main.cpp: drives setup()/loop() with scripted serial input and prints what the "board" writes.
#include "Arduino.h"
#include <string.h>
#include <string>
static uint32_t g_now = 0; static std::string g_in; static size_t g_pos = 0; static int g_pins[64]; static int g_adc[64]; static int g_out[64];
void pinMode(uint8_t p, uint8_t m) { if (m == INPUT_PULLUP) g_pins[p] = 1; }
int digitalRead(uint8_t p) { return g_pins[p]; }
void digitalWrite(uint8_t p, uint8_t v) { g_out[p] = v; }
int analogRead(uint8_t p) { return g_adc[p]; }
uint32_t millis() { return g_now; }
void delay(uint32_t ms) { g_now += ms; }
void SerialStub::begin(unsigned long) {}
int SerialStub::available() { return (int)(g_in.size() - g_pos); }
int SerialStub::read() { return g_pos < g_in.size() ? (unsigned char)g_in[g_pos++] : -1; }
size_t SerialStub::print(const char* s) { fputs(s, stdout); return strlen(s); }
size_t SerialStub::println(const char* s) { puts(s); return strlen(s); }
SerialStub Serial;
void setup(); void loop();
int main(int argc, char** argv) {
  // usage: main_harness "<commands separated by |>" <seconds>
  std::string cmds = argc > 1 ? argv[1] : ""; for (char& c : cmds) if (c == '|') c = '\n'; g_in = cmds + "\n";
  g_adc[34] = 2000; g_adc[35] = 2000;
  setup();
  uint32_t end = (uint32_t)((argc > 2 ? atof(argv[2]) : 5) * 1000);
  while (g_now < end) loop();
  fprintf(stderr, "LED run=%d mil=%d fault=%d\n", g_out[26], g_out[25], g_out[27]);
  return 0;
}
