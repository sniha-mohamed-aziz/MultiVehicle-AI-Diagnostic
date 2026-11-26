"""Deterministic simulated OBD-II-style readings. Every payload is labelled source="simulated".

These are generic synthetic profiles, NOT vehicle-specific and NOT real measurements.
Wokwi/ESP32 data will later arrive through the same sample schema.
"""
import math
import random

SCENARIOS: dict[str, dict] = {
    "normal": {"label": "Normal cruise", "description": "Steady cruising at moderate load.", "fuel_types": ["Petrol", "Diesel", "Hybrid"]},
    "overheating": {"label": "Rising coolant temperature", "description": "High load with coolant temperature climbing.", "fuel_types": ["Petrol", "Diesel", "Hybrid"]},
    "lean_mixture": {"label": "Low O2-sensor voltage", "description": "Upstream O2 sensor voltage stays low. Petrol/hybrid only.", "fuel_types": ["Petrol", "Hybrid"]},
    "rough_idle": {"label": "Irregular idle", "description": "Idling with unstable engine speed.", "fuel_types": ["Petrol", "Diesel", "Hybrid"]},
}

PARAM_KEYS = ["rpm", "coolant_temp_c", "engine_load_pct", "speed_kmh", "throttle_pct", "maf_gps", "map_kpa",
              "fuel_pressure_kpa", "o2_b1s1_v", "o2_b1s2_v"]


def _clip(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def generate_sample(scenario: str, seq: int, fuel_type: str = "Petrol") -> dict[str, float | None]:
    if scenario not in SCENARIOS:
        raise KeyError(scenario)
    rng = random.Random(f"{scenario}:{seq}")
    g = rng.gauss
    diesel = fuel_type.lower() == "diesel"

    s = {
        "rpm": 2100 + g(0, 25), "speed_kmh": 62 + g(0, 1.5), "engine_load_pct": 36 + g(0, 2),
        "throttle_pct": 21 + g(0, 1), "maf_gps": 11.5 + g(0, 0.4), "map_kpa": 58 + g(0, 2),
        "coolant_temp_c": 90 + seq * 0.05 + g(0, 0.4),
        "fuel_pressure_kpa": (450 if diesel else 380) + g(0, 7),
        "o2_b1s1_v": 0.45 + 0.4 * math.sin(seq * 1.7) + g(0, 0.03), "o2_b1s2_v": 0.65 + g(0, 0.03),
    }
    if scenario == "overheating":
        s.update(coolant_temp_c=98 + seq * 2.0 + g(0, 0.6), rpm=2850 + g(0, 30), speed_kmh=68 + g(0, 1.5),
                 engine_load_pct=78 + g(0, 2), throttle_pct=40 + g(0, 1.5), maf_gps=24 + g(0, 0.8), map_kpa=98 + g(0, 2))
    elif scenario == "lean_mixture":
        s.update(o2_b1s1_v=0.12 + g(0, 0.02), o2_b1s2_v=0.10 + g(0, 0.02), maf_gps=9.5 + g(0, 0.4))
    elif scenario == "rough_idle":
        s.update(rpm=750 + g(0, 110), speed_kmh=0.0, engine_load_pct=18 + g(0, 1.5), throttle_pct=4 + g(0, 0.4),
                 maf_gps=3.2 + g(0, 0.3), map_kpa=38 + g(0, 2), coolant_temp_c=88 + g(0, 0.4),
                 o2_b1s1_v=0.45 + 0.2 * math.sin(seq * 1.1) + g(0, 0.05))

    out: dict[str, float | None] = {
        "rpm": round(_clip(s["rpm"], 0, 12000), 0), "coolant_temp_c": round(_clip(s["coolant_temp_c"], -50, 200), 1),
        "engine_load_pct": round(_clip(s["engine_load_pct"], 0, 100), 1), "speed_kmh": round(_clip(s["speed_kmh"], 0, 400), 1),
        "throttle_pct": round(_clip(s["throttle_pct"], 0, 100), 1), "maf_gps": round(_clip(s["maf_gps"], 0, 700), 2),
        "map_kpa": round(_clip(s["map_kpa"], 0, 400), 0), "fuel_pressure_kpa": round(_clip(s["fuel_pressure_kpa"], 0, 300000), 0),
        "o2_b1s1_v": round(_clip(s["o2_b1s1_v"], 0, 1.5), 3), "o2_b1s2_v": round(_clip(s["o2_b1s2_v"], 0, 1.5), 3),
    }
    if diesel:
        out["o2_b1s1_v"] = None
        out["o2_b1s2_v"] = None
    return out
