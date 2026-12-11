"""In-process controllable simulators for the 3D dashboard (SIMULATION ONLY).

Provides two managed streams that ingest directly into the existing device buffer:
- OBD emulator (kind=obd_emulator, default OBD-EMU-01) using the same model as scripts/obd/vehicle_sim.py
- Wokwi-compatible ECU stream (kind=wokwi, default ESP32-VECU-01) with mode/fault controls

This does NOT replace the external Wokwi/gateway or the standalone OBD emulator scripts; it offers
an optional dashboard-controlled stream so users can pilot scenarios from the web UI.
"""
from __future__ import annotations

import math
import random
import threading
import time
from dataclasses import dataclass, field

from app.core.errors import AppError
from app.schemas.device import IngestBatch, IngestSample
from app.services import devices

OBD_SCENARIOS = ("normal", "overheating", "lean_mixture", "rough_idle")
OBD_MODES = ("idle", "cruise")
WOKWI_MODES = ("idle", "accel", "cruise", "decel")
WOKWI_FAULTS = ("P0300", "P0171", "P0115", "P0101", "P0217", "P0120")


def _now() -> float: return time.time()


@dataclass
class _Obd:
    running: bool = False
    scenario: str = "normal"
    mode: str = "idle"
    diesel: bool = False
    device_id: str = "OBD-EMU-01"
    extra_dtc: list[str] = field(default_factory=list)
    interval_s: float = 1.0
    seed: int = 1
    started_at: float | None = None
    samples_sent: int = 0
    last_error: str | None = None
    stop_event: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    thread: threading.Thread | None = None
    # model
    t: float = 0.0
    coolant: float = 40.0
    speed: float = 0.0
    seq: int = 0
    stored: list[str] = field(default_factory=list)
    fault_codes: list[str] = field(default_factory=list)
    cleared_at: float | None = None
    rng: random.Random = field(default_factory=lambda: random.Random(1))


@dataclass
class _Wokwi:
    running: bool = False
    mode: str = "idle"
    faults: list[str] = field(default_factory=list)
    device_id: str = "ESP32-VECU-01"
    interval_s: float = 0.5
    seed: int = 1
    started_at: float | None = None
    samples_sent: int = 0
    last_error: str | None = None
    stop_event: threading.Event = field(default_factory=threading.Event)
    lock: threading.Lock = field(default_factory=threading.Lock)
    thread: threading.Thread | None = None
    # model
    t: float = 0.0
    coolant: float = 45.0
    speed: float = 0.0
    rpm: float = 850.0
    throttle: float = 5.0
    seq: int = 0
    uptime_ms: int = 0
    stored: list[str] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    fault_since: dict[str, float] = field(default_factory=dict)
    rng: random.Random = field(default_factory=lambda: random.Random(1))


_OBD = _Obd()
_WOKWI = _Wokwi()


def _obd_reset(s: _Obd) -> None:
    s.t = 0.0; s.coolant = 40.0; s.speed = 0.0; s.seq = 0
    s.rng = random.Random(s.seed)
    base = {"overheating": ["P0217"], "lean_mixture": ["P0171"], "rough_idle": ["P0300"]}.get(s.scenario, [])
    s.fault_codes = list(dict.fromkeys(base + list(s.extra_dtc)))
    s.stored = list(s.fault_codes)
    s.cleared_at = None


def _obd_advance(s: _Obd, dt: float) -> None:
    s.t += dt
    if s.cleared_at is not None and s.t - s.cleared_at >= 20.0:
        s.stored, s.cleared_at = list(s.fault_codes), None
    target_speed = 80.0 if s.mode == "cruise" else 0.0
    s.speed += max(-8 * dt, min(6 * dt, target_speed - s.speed))
    target_t = 125.0 if s.scenario == "overheating" else 90.0
    s.coolant += (target_t - s.coolant) * min(1.0, dt / 60.0)


def _obd_sample(s: _Obd) -> dict:
    r = s.rng
    rpm = 800 + s.speed * 28 + r.gauss(0, 12)
    if s.scenario == "rough_idle":
        rpm += r.gauss(0, 140)
    rpm = max(500.0, rpm)
    load = min(100.0, 18 + s.speed * 0.45 + r.gauss(0, 1.2))
    tps = min(100.0, 3.5 + s.speed * 0.3 + r.gauss(0, 0.4))
    maf = max(1.0, rpm / 800 * 4.5 * (1 + s.speed / 60) + r.gauss(0, 0.15))
    out = {
        "rpm": round(rpm, 1),
        "coolant_temp_c": round(s.coolant + r.gauss(0, 0.3), 2),
        "engine_load_pct": round(load, 2),
        "speed_kmh": round(max(0.0, s.speed), 2),
        "throttle_pct": round(max(0.0, tps), 2),
        "maf_gps": round(maf, 3),
        "map_kpa": round(32 + load * 0.6 + r.gauss(0, 0.5), 2),
        "iat_c": round(25 + (s.coolant - 40) * 0.1, 2),
        "battery_v": round(14.1 + r.gauss(0, 0.05), 2),
        "stft_pct": round(r.gauss(0, 1.0) + (12 if s.scenario == "lean_mixture" else 0), 2),
        "ltft_pct": round(1.0 + (9 if s.scenario == "lean_mixture" else 0), 2),
        "fuel_system_status": 1 if s.coolant < 70 else 2,
        "fuel_pressure_kpa": round((28000 + load * 800) if s.diesel else (380 + r.gauss(0, 3)), 1),
    }
    if s.diesel:
        out["o2_b1s1_v"] = None; out["o2_b1s2_v"] = None
    elif s.scenario == "lean_mixture":
        out["o2_b1s1_v"] = round(max(0.02, 0.15 + r.gauss(0, 0.02)), 4)
        out["o2_b1s2_v"] = round(0.2 + r.gauss(0, 0.02), 4)
    else:
        out["o2_b1s1_v"] = round(min(1.0, max(0.0, 0.45 + 0.4 * math.sin(s.t * 2.2 * math.pi) * 0.9 + r.gauss(0, 0.02))), 4)
        out["o2_b1s2_v"] = round(min(1.0, max(0.0, 0.6 + r.gauss(0, 0.03))), 4)
    return out


def _obd_loop(s: _Obd) -> None:
    while not s.stop_event.is_set():
        with s.lock:
            _obd_advance(s, s.interval_s)
            sample = _obd_sample(s)
            batch = IngestBatch(device_id=s.device_id, samples=[IngestSample(seq=s.seq, **sample)], dtc=list(s.stored), pending_dtc=[], mil=bool(s.stored),
                                fuel_type="Diesel" if s.diesel else "Petrol", profile="dashboard_obd_diesel" if s.diesel else "dashboard_obd_petrol", state=s.mode,
                                ground_truth={"source": "dashboard", "scenario": s.scenario, "mode": s.mode})
            s.seq += 1
            try:
                devices.ingest("dashboard-obd", "obd_emulator", batch)
                s.samples_sent += 1
                s.last_error = None
            except Exception as e:
                s.last_error = str(e)
        s.stop_event.wait(s.interval_s)
    with s.lock:
        s.running = False


def obd_status() -> dict:
    with _OBD.lock:
        return {"running": _OBD.running, "scenario": _OBD.scenario, "mode": _OBD.mode, "diesel": _OBD.diesel, "device_id": _OBD.device_id,
                "extra_dtc": list(_OBD.extra_dtc), "interval_s": _OBD.interval_s, "samples_sent": _OBD.samples_sent, "stored_dtc": list(_OBD.stored), "last_error": _OBD.last_error}

def obd_start(*, scenario: str, mode: str, diesel: bool, device_id: str, extra_dtc: list[str], interval_s: float = 1.0, seed: int = 1) -> dict:
    if scenario not in OBD_SCENARIOS: raise AppError(400, "bad_scenario", f"Unknown scenario '{scenario}'")
    if mode not in OBD_MODES: raise AppError(400, "bad_mode", f"Unknown mode '{mode}'")
    with _OBD.lock:
        if _OBD.running:
            _OBD.scenario, _OBD.mode, _OBD.diesel, _OBD.extra_dtc = scenario, mode, diesel, list(extra_dtc)
            _obd_reset(_OBD)
            return obd_status()
        _OBD.scenario, _OBD.mode, _OBD.diesel = scenario, mode, diesel
        _OBD.device_id = (device_id or "OBD-EMU-01").strip() or "OBD-EMU-01"
        _OBD.extra_dtc = list(extra_dtc)
        _OBD.interval_s = max(0.2, min(5.0, float(interval_s)))
        _OBD.seed = int(seed)
        _OBD.stop_event = threading.Event()
        _OBD.samples_sent = 0; _OBD.last_error = None; _OBD.started_at = _now()
        _obd_reset(_OBD)
        _OBD.running = True
        _OBD.thread = threading.Thread(target=_obd_loop, args=(_OBD,), daemon=True, name="dashboard-obd-sim")
        _OBD.thread.start()
    return obd_status()

def obd_update(*, scenario: str | None = None, mode: str | None = None, diesel: bool | None = None, extra_dtc: list[str] | None = None) -> dict:
    with _OBD.lock:
        if scenario is not None:
            if scenario not in OBD_SCENARIOS: raise AppError(400, "bad_scenario", f"Unknown scenario '{scenario}'")
            _OBD.scenario = scenario
        if mode is not None:
            if mode not in OBD_MODES: raise AppError(400, "bad_mode", f"Unknown mode '{mode}'")
            _OBD.mode = mode
        if diesel is not None: _OBD.diesel = diesel
        if extra_dtc is not None: _OBD.extra_dtc = list(extra_dtc)
        base = {"overheating": ["P0217"], "lean_mixture": ["P0171"], "rough_idle": ["P0300"]}.get(_OBD.scenario, [])
        _OBD.fault_codes = list(dict.fromkeys(base + list(_OBD.extra_dtc)))
        _OBD.stored = list(_OBD.fault_codes)
        _OBD.cleared_at = None
        if _OBD.scenario != "overheating" and _OBD.coolant > 110: _OBD.coolant = 100.0
    return obd_status()

def obd_stop() -> dict:
    with _OBD.lock:
        _OBD.stop_event.set(); _OBD.running = False
    return obd_status()


# ---- Wokwi-compatible in-process stream ----

def _wokwi_reset(s: _Wokwi) -> None:
    s.t = 0.0; s.coolant = 45.0; s.speed = 0.0; s.rpm = 850.0; s.throttle = 5.0; s.seq = 0; s.uptime_ms = 0
    s.rng = random.Random(s.seed)
    s.stored = []; s.pending = []; s.fault_since = {}


def _wokwi_step(s: _Wokwi, dt: float) -> None:
    s.t += dt; s.uptime_ms += int(dt * 1000)
    target_speed = {"idle": 0.0, "accel": 90.0, "cruise": 75.0, "decel": 10.0}.get(s.mode, 0.0)
    target_throttle = {"idle": 4.0, "accel": 55.0, "cruise": 22.0, "decel": 0.0}.get(s.mode, 4.0)
    s.throttle += (target_throttle - s.throttle) * min(1.0, dt * 2.5)
    s.speed += max(-10 * dt, min(5 * dt, target_speed - s.speed))
    target_rpm = 820 + s.speed * 28 + s.throttle * 18
    if s.mode == "idle": target_rpm = 820 + s.throttle * 6
    s.rpm += (target_rpm - s.rpm) * min(1.0, dt * 3.0)
    if "P0300" in s.faults and s.mode in ("idle", "decel"):
        s.rpm += s.rng.gauss(0, 120)
    heat = 0.02 + (s.rpm / 7000) * 0.10 + (s.throttle / 100) * 0.05
    cool = 0.03 if s.speed > 10 else 0.015
    if "P0217" in s.faults: heat += 0.22; cool *= 0.2
    s.coolant = max(40.0, min(135.0, s.coolant + (heat - cool) * dt * 10))
    # DTC lifecycle (simple)
    now = s.t
    for f in s.faults:
        s.fault_since.setdefault(f, now)
        if now - s.fault_since[f] > 2.0 and f not in s.stored and f not in s.pending:
            s.pending.append(f)
        if now - s.fault_since[f] > 4.0 and f in s.pending:
            s.pending.remove(f); s.stored.append(f)
    # remove faults no longer active from pending only (stored stays until cleared)
    for f in list(s.pending):
        if f not in s.faults: s.pending.remove(f); s.fault_since.pop(f, None)
    for f in list(s.fault_since.keys()):
        if f not in s.faults and f not in s.stored: s.fault_since.pop(f, None)


def _wokwi_sample(s: _Wokwi) -> dict:
    r = s.rng
    load = min(100.0, 15 + s.throttle * 0.7 + (s.rpm / 7000) * 20)
    maf = max(1.0, s.rpm / 800 * 4.2 * (1 + s.speed / 80))
    if "P0101" in s.faults: maf = maf * 0.35 + abs(math.sin(s.t * 3.5)) * 18
    ect = s.coolant + r.gauss(0, 0.4)
    if "P0115" in s.faults: ect = -20 + abs(math.sin(s.t * 1.7)) * 140
    tps = max(0.0, min(100.0, s.throttle + r.gauss(0, 0.3)))
    if "P0120" in s.faults: tps = 12.0 + (math.sin(s.t * 0.7) * 2)  # stuck
    out = {
        "rpm": round(max(0.0, s.rpm + r.gauss(0, 8)), 1),
        "coolant_temp_c": round(ect, 2),
        "engine_load_pct": round(load + r.gauss(0, 1.0), 2),
        "speed_kmh": round(max(0.0, s.speed + r.gauss(0, 0.4)), 2),
        "throttle_pct": round(tps, 2),
        "maf_gps": round(maf + r.gauss(0, 0.15), 3),
        "map_kpa": round(30 + load * 0.7 + r.gauss(0, 0.6), 2),
        "fuel_pressure_kpa": round(380 + r.gauss(0, 3), 1),
        "iat_c": round(25 + (s.coolant - 40) * 0.1 + r.gauss(0, 0.3), 2),
        "battery_v": round(14.05 + r.gauss(0, 0.04), 2),
        "stft_pct": round(r.gauss(0, 1.0) + (12 if "P0171" in s.faults else 0), 2),
        "ltft_pct": round(1.0 + (9 if "P0171" in s.faults else 0), 2),
        "fuel_system_status": 1 if s.coolant < 70 else 2,
    }
    if "P0171" in s.faults:
        out["o2_b1s1_v"] = round(max(0.02, 0.12 + r.gauss(0, 0.02)), 4)
        out["o2_b1s2_v"] = round(max(0.02, 0.16 + r.gauss(0, 0.02)), 4)
    else:
        out["o2_b1s1_v"] = round(min(1.0, max(0.0, 0.45 + 0.35 * math.sin(s.t * 2.0) + r.gauss(0, 0.03))), 4)
        out["o2_b1s2_v"] = round(min(1.0, max(0.0, 0.62 + r.gauss(0, 0.03))), 4)
    return out


def _wokwi_loop(s: _Wokwi) -> None:
    while not s.stop_event.is_set():
        with s.lock:
            _wokwi_step(s, s.interval_s)
            sample = _wokwi_sample(s)
            batch = IngestBatch(
                device_id=s.device_id,
                samples=[IngestSample(seq=s.seq, uptime_ms=s.uptime_ms, **sample)],
                dtc=list(s.stored), pending_dtc=list(s.pending), mil=bool(s.stored),
                fuel_type="Petrol", profile="petrol_1.6_i4", state=s.mode,
                ground_truth={"source": "dashboard_wokwi_sim", "mode": s.mode, "faults": list(s.faults)},
            )
            s.seq += 1
            try:
                devices.ingest("dashboard-wokwi", "wokwi", batch)
                s.samples_sent += 1
                s.last_error = None
            except Exception as e:
                s.last_error = str(e)
        s.stop_event.wait(s.interval_s)
    with s.lock:
        s.running = False


def wokwi_status() -> dict:
    with _WOKWI.lock:
        return {"running": _WOKWI.running, "mode": _WOKWI.mode, "faults": list(_WOKWI.faults), "device_id": _WOKWI.device_id,
                "interval_s": _WOKWI.interval_s, "samples_sent": _WOKWI.samples_sent, "stored_dtc": list(_WOKWI.stored),
                "pending_dtc": list(_WOKWI.pending), "mil": bool(_WOKWI.stored), "last_error": _WOKWI.last_error}

def wokwi_start(*, mode: str, faults: list[str], device_id: str, interval_s: float = 0.5, seed: int = 1) -> dict:
    if mode not in WOKWI_MODES: raise AppError(400, "bad_mode", f"Unknown mode '{mode}'")
    bad = [f for f in faults if f not in WOKWI_FAULTS]
    if bad: raise AppError(400, "bad_fault", f"Unknown faults: {bad}")
    with _WOKWI.lock:
        if _WOKWI.running:
            _WOKWI.mode = mode
            _WOKWI.faults = list(dict.fromkeys(faults))
            return wokwi_status()
        _WOKWI.mode = mode
        _WOKWI.faults = list(dict.fromkeys(faults))
        _WOKWI.device_id = (device_id or "ESP32-VECU-01").strip() or "ESP32-VECU-01"
        _WOKWI.interval_s = max(0.2, min(5.0, float(interval_s)))
        _WOKWI.seed = int(seed)
        _WOKWI.stop_event = threading.Event()
        _WOKWI.samples_sent = 0; _WOKWI.last_error = None; _WOKWI.started_at = _now()
        _wokwi_reset(_WOKWI)
        _WOKWI.running = True
        _WOKWI.thread = threading.Thread(target=_wokwi_loop, args=(_WOKWI,), daemon=True, name="dashboard-wokwi-sim")
        _WOKWI.thread.start()
    return wokwi_status()

def wokwi_update(*, mode: str | None = None, faults: list[str] | None = None, clear_dtc: bool = False) -> dict:
    with _WOKWI.lock:
        if mode is not None:
            if mode not in WOKWI_MODES: raise AppError(400, "bad_mode", f"Unknown mode '{mode}'")
            _WOKWI.mode = mode
        if faults is not None:
            bad = [f for f in faults if f not in WOKWI_FAULTS]
            if bad: raise AppError(400, "bad_fault", f"Unknown faults: {bad}")
            _WOKWI.faults = list(dict.fromkeys(faults))
        if clear_dtc:
            _WOKWI.stored = []; _WOKWI.pending = []; _WOKWI.fault_since = {}
    return wokwi_status()

def wokwi_stop() -> dict:
    with _WOKWI.lock:
        _WOKWI.stop_event.set(); _WOKWI.running = False
    return wokwi_status()
