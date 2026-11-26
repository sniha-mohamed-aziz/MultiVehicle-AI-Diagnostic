#pragma once
/*
 * AutoDiag Pro - ESP32 Virtual ECU : board wiring and defaults.
 * Every pin below MUST match diagram.json (tools/check_diagram.py verifies it).
 * No network credentials live here: the ESP32 only talks over the serial port.
 */

#define VECU_DEVICE_ID      "ESP32-VECU-01"
#define VECU_PROTOCOL_VER   1
#define VECU_SERIAL_BAUD    115200
#define VECU_REPORT_MS      500     // JSON sample period (2 Hz). Changeable at runtime: `rate <ms>`
#define VECU_PHYSICS_MS     50      // physics integration step (20 Hz)

// Inputs (buttons are active-LOW with INPUT_PULLUP, other leg to GND)
#define PIN_BTN_START       13      // engine start / stop
#define PIN_BTN_MODE        14      // cycle driving condition (idle > accel > cruise > decel > hot > auto)
#define PIN_BTN_FAULT_SEL   32      // select next fault in the list
#define PIN_BTN_FAULT_TOG   33      // inject / remove the selected fault
// Analog inputs (ADC1 only, so they keep working if Wi-Fi is ever added)
#define PIN_POT_PEDAL       34      // accelerator pedal 0..100 %  (manual drive when moved)
#define PIN_POT_AMBIENT     35      // ambient temperature -10..50 degC
// Outputs
#define PIN_LED_RUN         26      // green : engine running
#define PIN_LED_MIL         25      // red   : check-engine lamp (a DTC is stored)
#define PIN_LED_FAULT       27      // yellow: at least one fault is currently injected

#define ADC_MAX             4095
#define POT_ACTIVE_DELTA    60      // ADC counts the pedal pot must move before it overrides the drive mode
