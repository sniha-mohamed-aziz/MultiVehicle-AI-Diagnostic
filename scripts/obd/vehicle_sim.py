"""Small deterministic vehicle model behind the ELM327 emulator. SOFTWARE SIMULATION - not a vehicle.

Scenarios mirror the backend's simulated ones (normal, overheating, lean_mixture, rough_idle) so results are comparable."""
import math
import random

SCENARIO_DTC = {"overheating": ["P0217"], "lean_mixture": ["P0171"], "rough_idle": ["P0300"]}
FUEL_STATUS = {"open_loop_cold": 1, "closed_loop": 2}


class VehicleSim:
    def __init__(self, scenario: str = "normal", diesel: bool = False, seed: int = 1, extra_dtc: list[str] | None = None,
                 mode: str = "idle", redetect_s: float = 20.0):
        if scenario not in ("normal", "overheating", "lean_mixture", "rough_idle"):
            raise ValueError(f"unknown scenario {scenario}")
        self.scenario, self.diesel, self.mode = scenario, diesel, mode
        self.rng = random.Random(seed)
        self.t = 0.0
        self.engine_on = True
        self.fault_codes = list(dict.fromkeys(SCENARIO_DTC.get(scenario, []) + (extra_dtc or [])))
        self.stored: list[str] = list(self.fault_codes)     # stored from the start (simple: the car "already has" them)
        self.redetect_s = redetect_s
        self._cleared_at: float | None = None
        self.coolant = 40.0
        self.speed = 0.0

    def clear_dtc(self) -> None:
        self.stored, self._cleared_at = [], self.t

    def mil(self) -> bool:
        return bool(self.stored)

    def advance(self, dt: float) -> None:
        self.t += dt
        if self._cleared_at is not None and self.t - self._cleared_at >= self.redetect_s:
            self.stored, self._cleared_at = list(self.fault_codes), None     # an unresolved fault is re-detected
        target_speed = {"idle": 0.0, "cruise": 80.0}.get(self.mode, 0.0)
        self.speed += max(-8 * dt, min(6 * dt, target_speed - self.speed))
        target_t = 125.0 if self.scenario == "overheating" else 90.0
        self.coolant += (target_t - self.coolant) * min(1.0, dt / 60.0)

    def sample(self) -> dict:
        r, t = self.rng, self.t
        rpm = 800 + self.speed * 28 + r.gauss(0, 12)
        if self.scenario == "rough_idle":
            rpm += r.gauss(0, 140)
        rpm = max(500.0, rpm)
        load = min(100.0, 18 + self.speed * 0.45 + r.gauss(0, 1.2))
        tps = min(100.0, 3.5 + self.speed * 0.3 + r.gauss(0, 0.4))
        maf = max(1.0, rpm / 800 * 4.5 * (1 + self.speed / 60) + r.gauss(0, 0.15))
        s = {"rpm": rpm, "coolant_temp_c": self.coolant + r.gauss(0, 0.3), "engine_load_pct": load, "speed_kmh": max(0.0, self.speed),
             "throttle_pct": max(0.0, tps), "maf_gps": maf, "map_kpa": 32 + load * 0.6 + r.gauss(0, 0.5),
             "iat_c": 25 + (self.coolant - 40) * 0.1, "battery_v": 14.1 + r.gauss(0, 0.05),
             "stft_pct": r.gauss(0, 1.0) + (12 if self.scenario == "lean_mixture" else 0), "ltft_pct": 1.0 + (9 if self.scenario == "lean_mixture" else 0)}
        if self.diesel:
            s["fuel_pressure_kpa"] = 28000 + load * 800
        else:
            s["fuel_pressure_kpa"] = 380 + r.gauss(0, 3)
            if self.scenario == "lean_mixture":
                s["o2_b1s1_v"] = max(0.02, 0.15 + r.gauss(0, 0.02)); s["o2_b1s2_v"] = 0.2 + r.gauss(0, 0.02)
            else:
                s["o2_b1s1_v"] = 0.45 + 0.4 * math.sin(t * 2.2 * math.pi / 1.0) * 0.9 + r.gauss(0, 0.02)
                s["o2_b1s2_v"] = 0.6 + r.gauss(0, 0.03)
            s["o2_b1s1_v"] = min(1.0, max(0.0, s["o2_b1s1_v"])); s["o2_b1s2_v"] = min(1.0, max(0.0, s["o2_b1s2_v"]))
        s["fuel_system_status"] = 1 if self.coolant < 70 else 2
        return s
