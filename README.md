# AutoDiag Pro — Multi-Vehicle AI Engine Diagnostic (premium 3D edition)

FastAPI + SQLAlchemy backend, React + TypeScript + Vite + Tailwind + React Three Fiber frontend.

## Honest status
- **Simulation-only project.** Sensor data is SIMULATED: by the backend, by the **Wokwi virtual ECU** (ESP32 firmware model) or by a **software ELM327 emulator**.
  Diagnostics carry their true source (`simulated`, `wokwi`, `obd_emulator`). No real vehicle, adapter or ESP32 is used. No Firebase credentials in the repo.
- AI: transparent DEMO rules by default; optional `AI_PROVIDER=ml` model **trained on simulated datasets** (validated on simulators only, see below).
- Vehicle catalog (`datasets/vehicle_catalog.csv`) is a starter set, not an official database.
- 3D: a procedural **generic reference body** is shown unless a licensed GLB is registered for that make/model in
  `datasets/model_assets.json`. The viewer never presents a generic body as the selected car.
- 3D highlights are indicative output of the DEMO rules, not physically confirmed fault locations.

## Authentication & Firebase (optional, off by default)

The app runs out of the box in `AUTH_MODE=apikey` (development only). To use real accounts - registration, login,
password reset, Admin/Technician roles with admin approval, per-user data isolation and a Firestore mirror - follow
**[docs/FIREBASE_SETUP.md](docs/FIREBASE_SETUP.md)**. No Firebase credentials are included and nothing is connected until you
provide them. Rules: `firestore.rules`; first admin: `scripts/set_admin.py`.

## Install
```bash
# Backend (Python 3.10+)
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # edit SECRET_KEY / API_KEYS for anything beyond local use
# Frontend (Node 20+)
cd ../frontend && npm install && cp .env.example .env
```

## Run
```bash
# Terminal 1 — backend (optionally load labelled DEMO data first: python ../scripts/seed_demo.py)
cd backend && source .venv/bin/activate && uvicorn app.main:app --reload --port 8000
# Terminal 2 — frontend
cd frontend && npm run dev        # http://localhost:5173  (proxies /api to :8000)
```
API docs: http://localhost:8000/docs · Health: http://localhost:8000/api/health

PostgreSQL: set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/autodiag` in `backend/.env`.

## Tests
```bash
cd backend && pytest -q            # API, AI rules, PDF/QR, security, Firebase-mode auth, device ingestion, ELM327 emulator/client
make -C firmware/wokwi all         # ECU model unit tests, main.cpp type-check, diagram/pin consistency
cd frontend && npm test && npm run build
cd firestore-tests && npm install && npm test   # Firestore rules (needs Java + emulator)
```

## Simulation streams (Wokwi virtual ECU, software OBD emulator)
**This project is simulation-only: no real vehicle, ESP32 or OBD adapter is used or supported.** Device gateways push simulated samples to
`POST /api/ingest/samples` (auth: `X-Device-Token`, configured in `DEVICE_TOKENS`, see `backend/.env.example`); the UI (Diagnostic → *Live simulation*)
or `POST /api/diagnostics/from-device` then analyses the last N samples. Data labelled `wokwi`/`obd_emulator` can only enter through this path.
```bash
pip install -r scripts/requirements-gateway.txt
# Wokwi ESP32 virtual ECU  -> see firmware/wokwi/README.md (build, launch, fault injection)
DEVICE_TOKEN=<wokwi token> python scripts/ecu_gateway.py --source rfc2217://localhost:4000
# Software ELM327 emulator (DTC modes 03/07/04 + live PIDs) and its gateway
python scripts/elm327_emulator.py --scenario lean_mixture --dtc P0420 &
DEVICE_TOKEN=<obd_emulator token> python scripts/obd_gateway.py --port socket://127.0.0.1:35000 --device-id OBD-EMU-01
```
Host checks of the firmware model: `make -C firmware/wokwi all`. Labelled synthetic datasets: `datasets/wokwi/` (`firmware/wokwi/tools/gen_dataset.py`).

## AI model trained on datasets (`ml/`)
`AI_PROVIDER=ml` (after `pip install -r backend/requirements-ml.txt`) uses a multi-label random forest for P0300, P0171, P0115, P0101, P0217, P0120, plus the DEMO rules and DTC handling.
* Training data: ~186k simulated rows from randomised runs of the firmware ECU model (3 vehicle profiles, 0–3 simultaneous faults, ambient/hot-day variation, abnormal-reading
  distractors) + the backend's simulated scenarios — regenerate with `python ml/gen_sim_dataset.py && python ml/train_sim_model.py`.
* Evaluation (split **by run**, never by window): macro-F1 0.82 on unseen Wokwi runs, 0.90 on an unseen vehicle profile, DEMO rules alone 0.17; false alarms on healthy windows 1–1.4 %.
  Weak spot: P0217 (over-temperature builds up slowly, recall ≈ 0.3–0.7). Transfer between the two simulators is poor when trained on one only (healthy false alarms ≈ 96 %) — the shipped model is trained on both.
* **Validated on simulators only.** It has never seen a real vehicle; scores are not calibrated probabilities; results are labelled `MODEL · SIMULATION-TRAINED`. If the model cannot load, the app falls back to the DEMO rules and `/api/health` says so.
* The real-vehicle DieselOBD dataset was evaluated separately (`ml/README.md`): it does not support a generalising classifier with 8 vehicles, so it is not used for the shipped model.

## Included 3D test model
The catalog entry **Demo → Khronos CarConcept (3D test asset)** loads a real GLB (CC BY 4.0, see `docs/ATTRIBUTIONS.md`) to demonstrate the exact-model path, x-ray and component picking (engine only). Its specs are placeholders.

## Adding a real 3D model
1. `scripts/optimize_glb.sh in.glb frontend/public/models/<name>.glb` (Draco + WebP).
2. Register it in `datasets/model_assets.json`: `"Brand|Model": {"url": "/models/<name>.glb", "license": "...", "yaw_deg": 90, "component_map": {"engine": ["NodeName"], ...}}`.
   glTF models face +Z (`yaw_deg` 90 turns the front to +X). Only mapped components are selectable.

## Frontend features
Cinematic dashboard, drag-rotate / scroll-zoom / camera presets (3/4, front, rear, side, top, engine bay), X-ray,
component picking, scan animation driven by real run state (samples received → analysis in flight → stored result),
adaptive quality (auto step-down), lazy-loaded 3D chunk, 2D SVG fallback without WebGL (`?nowebgl=1` to test),
reduced-motion support (OS setting or Settings page), Framer Motion route transitions + GSAP count-ups.

## Security notes
CIN: 8 digits, Fernet-encrypted at rest, returned masked (`****1234`), never on the public verify page, redacted from logs
and validation errors. `X-API-Key` roles (viewer/operator) are the development-only mode; a key in a browser bundle is not a secret.
Production refuses to start unless `AUTH_MODE=firebase` is configured. With Firebase: ID tokens verified server-side (revocation checked),
roles in custom claims, technicians see only their own records (404 otherwise), PDFs/QR restricted to owner/admin, Firestore client writes denied.

## Remaining tasks
An AI model validated on real vehicle data (needs recordings of many real cars; out of scope for the simulation-only build); run Firestore rules tests with the emulator and test against a real Firebase project; rate limiting / App Check; validation of the ESP32 build and Wokwi circuit on a real toolchain (`pio run`, Wokwi load); persistent device storage (the buffer is in memory); licensed per-model GLBs;
Alembic migrations; E2E tests in CI.
