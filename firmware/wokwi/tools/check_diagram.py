#!/usr/bin/env python3
"""Validate diagram.json / wokwi.toml / platformio.ini and cross-check pins against include/config.h.
Static check only: it proves the files are consistent, NOT that Wokwi renders/runs them."""
import json, re, sys, configparser
from pathlib import Path

root = Path(__file__).resolve().parent.parent
errors = []
def err(m): errors.append(m)

cfg = (root / "include/config.h").read_text()
pins = {m.group(1): int(m.group(2)) for m in re.finditer(r"#define\s+(PIN_\w+)\s+(\d+)", cfg)}

def gpio(name):  # Wokwi DevKit V1 labels -> GPIO number
    m = re.fullmatch(r"D(\d+)", name)
    if m: return int(m.group(1))
    return {"RX2": 16, "TX2": 17, "VP": 36, "VN": 39}.get(name)

d = json.loads((root / "diagram.json").read_text())
parts = {p["id"]: p for p in d["parts"]}
if d.get("version") != 1: err("diagram version must be 1")
if parts.get("esp", {}).get("type") != "wokwi-esp32-devkit-v1": err("part 'esp' must be wokwi-esp32-devkit-v1")

# net map: endpoint -> peer endpoints
nets = {}
for a, b, *_ in d["connections"]:
    nets.setdefault(a, set()).add(b); nets.setdefault(b, set()).add(a)
    for ep in (a, b):
        pid = ep.split(":")[0]
        if not pid.startswith("$") and pid not in parts: err(f"connection references unknown part {pid}")

def esp_gpio_of(part_pin):   # which ESP GPIO is wired (directly or through a resistor) to this part pin
    seen, todo = set(), [part_pin]
    while todo:
        n = todo.pop()
        if n in seen: continue
        seen.add(n)
        for peer in nets.get(n, ()):
            if peer.startswith("esp:"):
                g = gpio(peer[4:])
                if g is not None: return g
            pid, pin = peer.split(":")
            if pid.startswith("r") and pid in parts:        # pass through resistor
                todo.append(f"{pid}:{'2' if pin == '1' else '1'}")
    return None

expect = {  # config.h pin -> part pin
    "PIN_BTN_START": "btnStart:1.l", "PIN_BTN_MODE": "btnMode:1.l", "PIN_BTN_FAULT_SEL": "btnFaultSel:1.l", "PIN_BTN_FAULT_TOG": "btnFaultTog:1.l",
    "PIN_POT_PEDAL": "potPedal:SIG", "PIN_POT_AMBIENT": "potAmbient:SIG",
    "PIN_LED_RUN": "ledRun:A", "PIN_LED_MIL": "ledMil:A", "PIN_LED_FAULT": "ledFault:A",
}
for k, partpin in expect.items():
    if k not in pins: err(f"{k} missing in config.h"); continue
    g = esp_gpio_of(partpin)
    if g != pins[k]: err(f"{k}={pins[k]} in config.h but {partpin} is wired to GPIO {g}")
for k in pins:
    if k not in expect: err(f"{k} in config.h has no entry in the checker (add it)")
# ADC1-only analog pins, no strapping/flash pins, no duplicates
for k in ("PIN_POT_PEDAL", "PIN_POT_AMBIENT"):
    if pins.get(k) not in (32, 33, 34, 35, 36, 39): err(f"{k} must be an ADC1 pin")
if len(set(pins.values())) != len(pins): err("duplicate GPIO in config.h")
for k, v in pins.items():
    if v in (0, 2, 5, 6, 7, 8, 9, 10, 11, 12, 15): err(f"{k}={v} is a strapping/flash pin")
# every button/LED must return to GND, serial monitor wired
for pid in ("btnStart", "btnMode", "btnFaultSel", "btnFaultTog"):
    if not any(p.startswith("esp:GND") for p in nets.get(f"{pid}:2.l", ())): err(f"{pid} has no GND leg")
for pid in ("ledRun", "ledMil", "ledFault"):
    if not any(p.startswith("esp:GND") for p in nets.get(f"{pid}:C", ())): err(f"{pid} cathode not on GND")
for pid in ("potPedal", "potAmbient"):
    if "esp:3V3" not in nets.get(f"{pid}:VCC", ()) or not any(p.startswith("esp:GND") for p in nets.get(f"{pid}:GND", ())): err(f"{pid} supply wiring incomplete")
if "$serialMonitor:RX" not in nets.get("esp:TX0", ()): err("esp:TX0 not wired to serial monitor")

# wokwi.toml / platformio.ini
toml = (root / "wokwi.toml").read_text()
if "rfc2217ServerPort = 4000" not in toml: err("wokwi.toml: rfc2217ServerPort = 4000 missing")
for key in ("firmware", "elf"):
    m = re.search(rf"^{key}\s*=\s*[\"']([^\"']+)[\"']", toml, re.M)
    if not m: err(f"wokwi.toml: {key} missing")
    elif ".pio/build/esp32dev" not in m.group(1): err(f"wokwi.toml: {key} path should point into .pio/build/esp32dev")
ini = configparser.ConfigParser(); ini.read(root / "platformio.ini")
if "env:esp32dev" not in ini: err("platformio.ini: env:esp32dev missing")
else:
    e = ini["env:esp32dev"]
    if "espressif32" not in e.get("platform", ""): err("platformio.ini: platform must be espressif32")
    if e.get("framework") != "arduino": err("platformio.ini: framework must be arduino")
    if e.get("board") != "esp32dev": err("platformio.ini: board must be esp32dev")
    if f"{re.search(r'VECU_SERIAL_BAUD\s+(\d+)', cfg).group(1)}" != e.get("monitor_speed", ""): err("monitor_speed != VECU_SERIAL_BAUD")

if errors:
    print("FAIL"); [print(" -", m) for m in errors]; sys.exit(1)
print(f"OK: diagram.json, wokwi.toml, platformio.ini valid; {len(expect)} pins in config.h match the wiring (static check only)")
