// Minimal host stand-in for the Arduino API used by src/main.cpp. It exists ONLY to type-check main.cpp with g++ on a
// machine without the ESP32 toolchain (`make check-main`). It is NOT the real Arduino core and proves nothing about
// linking or behaviour on the ESP32 - run `pio run` for that.
#pragma once
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#define HIGH 1
#define LOW 0
#define INPUT 0
#define OUTPUT 1
#define INPUT_PULLUP 2
void pinMode(uint8_t, uint8_t);
int digitalRead(uint8_t);
void digitalWrite(uint8_t, uint8_t);
int analogRead(uint8_t);
uint32_t millis();
void delay(uint32_t);
struct SerialStub {
  void begin(unsigned long);
  int available();
  int read();
  size_t print(const char*);
  size_t println(const char*);
};
extern SerialStub Serial;
