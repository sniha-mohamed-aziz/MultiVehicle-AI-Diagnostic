# AutoDiag Pro — ESP32 Virtual ECU (Wokwi)

A **virtual engine ECU** running on a **simulated ESP32 DevKit V1** in [Wokwi](https://wokwi.com). It produces OBD-II-style
parameters from a small physics model (gears, throttle → manifold pressure → air flow, thermostat + fan, closed-loop lambda,
battery/alternator) and lets you **inject faults** (P0300, P0171, P0115, P0101, P0217, P0120) with buttons or serial commands.
A local gateway forwards the JSON stream to the AutoDiag Pro backend.

> **This is a software simulation.** It is not a vehicle and does **not** speak real OBD-II / CAN. Backend diagnostics built from it
> are labelled `wokwi` ("SIMULATED by the Wokwi virtual ECU"). The whole project is simulation-only.

## Architecture

```
 Wokwi (simulated ESP32 + buttons/pots/LEDs)          your PC
 ┌──────────────────────────────────────┐   RFC2217   ┌──────────────────┐  HTTP + X-Device-Token  ┌──────────────┐
 │ main.cpp (Arduino glue)              │  port 4000  │ scripts/         │  POST /api/ingest/      │ FastAPI      │
 │  └ ecu_model.cpp (pure C++ physics,  │────────────▶│ ecu_gateway.py   │────────────────────────▶│ backend      │──▶ UI / PDF
 │    faults, DTC lifecycle, CLI, JSON) │ JSON Lines  │ retry + buffering│  samples                │ ring buffer  │
 └──────────────────────────────────────┘ 115200 bd   └──────────────────┘                         └──────────────┘
```

* The firmware never talks to the network (no Wi-Fi, no credentials). The gateway holds the only secret: a **device token**.
* JSON Lines over serial: lines starting with `{` are data, lines starting with `#` are human-readable text.
* No RTC on the ESP32: samples carry `uptime_ms`; the gateway adds the wall-clock `received_at`.
* `ground_truth` (injected faults, drive mode) is included for dataset labelling and is **never** given to the AI provider.

## Files

| Path | Purpose |
|---|---|
| `platformio.ini`, `wokwi.toml`, `diagram.json` | build config, Wokwi project config (RFC2217 on port 4000), circuit |
| `include/config.h` | device id, baud, report period, **pin map** (must match `diagram.json`) |
| `include/ecu_model.h`, `src/ecu_model.cpp` | pure C++11 model: physics, 8 faults, DTC lifecycle, profiles, CLI parser, JSON writer |
| `src/main.cpp` | Arduino glue: serial CLI, buttons, pots, LEDs, report loop |
| `test/native/test_ecu.cpp`, `test/stubs/*` | host unit tests and a host stub to type-check `main.cpp` |
| `tools/check_diagram.py` | validates `diagram.json` / `wokwi.toml` / `platformio.ini` and cross-checks pins with `config.h` |
| `tools/sim_native.cpp`, `tools/gen_dataset.py` | host runner and labelled dataset generator (`datasets/wokwi/`) |
| `../../scripts/ecu_gateway.py` | serial/RFC2217 → backend gateway |

## Requirements

* Python 3.10+, [PlatformIO Core](https://docs.platformio.org/en/latest/core/installation/) (`pip install platformio`) — or the PlatformIO IDE extension
* VS Code + the **Wokwi for VS Code** extension (free community licence — sign in once through the extension; no key is stored in this repo)
* `pip install -r scripts/requirements-gateway.txt` (pyserial) for the gateway
* A running backend (`backend/`, see root README) with a device token configured (below)

## 1. Configure the backend token

Pick a long random token and register it as a `wokwi` device in `backend/.env`:

```bash
python -c "import secrets; print('wokwi-gw:wokwi:' + secrets.token_urlsafe(32))"
# backend/.env
DEVICE_TOKENS=wokwi-gw:wokwi:<paste the generated token part>
```

Format is `name:kind:token` (comma-separated for several). Kinds: `wokwi`, `obd_emulator`, `obd`. Tokens shorter than 16 chars are ignored.
Restart the backend afterwards. With no `DEVICE_TOKENS`, ingestion is disabled.

## 2. Build

```bash
cd firmware/wokwi
pio run -e esp32dev          # → .pio/build/esp32dev/firmware.bin + firmware.elf
```

Host checks that need no toolchain (these are what were actually run while developing; see "Verification status"):

```bash
make -C firmware/wokwi all   # unit tests + main.cpp type-check + diagram/pin consistency
```

## 3. Launch the simulation

1. Open the folder `firmware/wokwi` in VS Code.
2. `F1` → **Wokwi: Start Simulator**. Keep the simulator tab **visible** (Wokwi pauses background tabs, which stops serial output).
3. The serial monitor shows `# AutoDiag Pro Virtual ECU v1 …` and JSON lines. The RFC2217 server is now on `localhost:4000`.
4. Press the green **START/STOP** button (or type `start` in the serial monitor).

## 4. Connect it to the backend

```bash
export DEVICE_TOKEN=<the token>          # Windows PowerShell: $env:DEVICE_TOKEN="<the token>"
python scripts/ecu_gateway.py --source rfc2217://localhost:4000 --backend http://localhost:8000
```

Open the web app → **Diagnostic** → *Data source: Live device (Wokwi / OBD)* → choose `ESP32-VECU-01` → **Start diagnostic**.
The backend analyses the last 60 samples (and the DTCs the ECU reports) with the DEMO rule engine.
Equivalent API call: `POST /api/diagnostics/from-device {"vehicle_id": 1, "device_id": "ESP32-VECU-01"}`.

The gateway reconnects to Wokwi if the simulation restarts, buffers up to 2000 samples while the backend is down (oldest dropped and counted),
and retries with exponential back-off. Without a backend or without Wokwi you can still use the **offline mode** below.

## Controls

| Control | Action |
|---|---|
| START/STOP button (GPIO13) | engine start / stop |
| MODE button (GPIO14) | cycle idle → accel → cruise → decel → hot day → auto |
| FAULT SEL (GPIO32) / FAULT ON/OFF (GPIO33) | select the next fault / inject or remove it |
| Pedal pot (GPIO34) | manual accelerator once moved (`throttle auto` returns control) |
| Ambient pot (GPIO35) | −10…50 °C ambient |
| LEDs 26 / 25 / 27 | green = running, red = MIL (a DTC is stored), yellow = a fault is injected |

### Serial commands (Serial Monitor)

```
start | stop | status | snapshot            mode idle|accel|cruise|decel|auto|hot|normal
throttle <0-100>|auto   speed <kmh>   ambient <C>   thermal <scale>   profile [id]
fault list | fault <P0300|P0171|P0115|P0101|P0217|P0120|noise|batt|misfire|lean|ect|maf|overtemp|tps> [on|off] | fault clear
dtc | dtc clear       rate <ms>   stream on|off   seed <n>
```

## Behaviour and fault signatures

States: **OFF → CRANKING → IDLE ↔ ACCEL ↔ CRUISE ↔ DECEL**, plus *hot day* (coolant 98–103 °C, no fault) and manual pedal.

| Fault | Effect on the readings | Backend DEMO rule that fires |
|---|---|---|
| P0300 misfire | idle RPM oscillates (σ ≥ 80 rpm), load/MAP shift, fuel trim changes | rough idle |
| P0171 lean | O2 B1S1 stuck low (<0.25 V), positive fuel trims | lean mixture |
| P0115 ECT circuit | coolant reading goes implausible (sensor fault, true temperature unchanged) | DTC only (known code) |
| P0101 MAF | air-flow reading biased vs. RPM/MAP | DTC only |
| P0217 over-temperature | cooling degraded → coolant rises above 105 °C, fan on | coolant over-temperature |
| P0120 TPS | throttle reading stuck/implausible vs. pedal and MAP | DTC only |
| `noise`, `batt` | abnormal-reading cases (noisy sensors, low battery) without a DTC | — |

DTC lifecycle: a fault must persist for a confirmation time → **pending** (`pending_dtc`) → **stored** (`dtc`, MIL on).
Removing the fault does not clear the code; `dtc clear` does (like OBD mode 04). Multiple faults can be active at once.

Vehicle profiles (`profile` command, table `kProfiles` in `src/ecu_model.cpp`): `petrol_1.6_i4`, `petrol_1.0_i3`, `diesel_2.0_i4`
(diesel reports `null` O2 and common-rail pressure). Add a row to add a vehicle.

## Offline simulation mode (no Wokwi, no network)

The exact same model/CLI code runs on the host:

```bash
make -C firmware/wokwi sim
/tmp/vecu_build/sim_native --seconds 90 --script "0:start;0:mode idle;15:fault P0300" > run.jsonl
python scripts/ecu_gateway.py --source replay:run.jsonl --backend http://localhost:8000     # or inspect run.jsonl directly
python firmware/wokwi/tools/gen_dataset.py        # 13 labelled datasets in datasets/wokwi/ (normal, each fault, multi-fault, hot day, diesel)
```

## JSON sample (one line per report, 2 Hz by default)

```json
{"v":1,"type":"sample","device_id":"ESP32-VECU-01","seq":57,"uptime_ms":28500,"profile":"petrol_1.6_i4","fuel_type":"Petrol","state":"idle",
 "readings":{"rpm":998,"coolant_temp_c":41.7,"engine_load_pct":28.9,"speed_kmh":0.0,"throttle_pct":3.9,"maf_gps":4.58,"map_kpa":34.1,
 "fuel_pressure_kpa":387,"o2_b1s1_v":0.291,"o2_b1s2_v":0.274},"extra":{"iat_c":27.4,"battery_v":14.05,"stft_pct":1.0,"ltft_pct":1.0,"fuel_system_status":1},
 "dtc":["P0300"],"pending_dtc":[],"mil":true,"ground_truth":{"drive":"idle","hot_day":false,"faults":["P0300"]}}
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| Gateway prints "source unavailable … retrying" | the simulation is not running, or its tab is hidden; start it (step 3) and keep the tab visible |
| `Backend rejected the device token (HTTP 401)` | `DEVICE_TOKEN` must equal the token part of an entry in the backend's `DEVICE_TOKENS`; restart the backend after editing `.env` |
| HTTP 409 `device_id_conflict` | that device id was first used with another token; restart the backend (buffer is in memory) or use `--device-id` |
| UI says "No device has streamed data yet" | gateway not running / wrong backend URL; check `GET /api/devices/` |
| `device_data_stale` | no samples in the last 2 minutes: gateway stopped or simulation paused |
| Build error "firmware.bin not found" in Wokwi | run `pio run -e esp32dev` first; Wokwi does not compile |
| No serial output in Wokwi | press START (engine off still streams OFF-state samples, but nothing changes); check `# …` banner appears |
| `pio run` cannot download the platform | needs internet access to the PlatformIO registry; the host tests (`make all`) do not |

## Verification status (honest)

Verified in the development environment (no ESP32 toolchain, PlatformIO registry unreachable, no Wokwi):

* ECU model + CLI + JSON compile with `g++ -std=c++11 -Wall -Wextra -Werror`; **39,764 assertions** pass (`make test`): ranges for 3 profiles × 5 drive modes,
  determinism, each fault's effect, multi-fault, DTC lifecycle, clearing, engine OFF, diesel, JSON contract, CLI robustness.
* `src/main.cpp` **type-checks and runs** against a host Arduino *stub* (not the real core).
* `diagram.json` / `wokwi.toml` / `platformio.ini` are valid and the 9 pins in `config.h` match the wiring (static check).
* The firmware's JSON stream → gateway → backend → DEMO analysis path works end-to-end (backend test-suite, plus a live run over real HTTP).

**NOT verified:** `pio run` for the real ESP32 target (compile/link, flash size), loading `diagram.json` in Wokwi (part/pin names were taken from the
wokwi-elements sources but never rendered), the simulation running in Wokwi, and the RFC2217 link to a real Wokwi instance.
If the first `pio run` or Wokwi load reports something, that is the place to look.
