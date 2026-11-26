"""Feature extraction shared by TRAINING (ml/) and SERVING (ml_provider). One definition => no train/serve skew.

Input is exactly what the backend has at inference time: per-parameter aggregates (mean, min, max, std) of the submitted window."""
import math

PARAMS = ["rpm", "coolant_temp_c", "engine_load_pct", "speed_kmh", "throttle_pct", "maf_gps", "map_kpa",
          "fuel_pressure_kpa", "o2_b1s1_v", "o2_b1s2_v"]
STATS = ("mean", "min", "max", "std")
MISSING = -1.0                      # sentinel for an absent sensor (diesel has no O2): trees split on it, plus an explicit flag


def feature_names() -> list[str]:
    return ([f"{p}_{s}" for p in PARAMS for s in STATS]
            + ["has_o2", "maf_per_rpm_map", "load_per_map", "rpm_cv", "o2_range", "coolant_range", "tps_minus_load"])


def featurize(agg: dict[str, tuple[float, float, float, float]]) -> list[float]:
    """agg: parameter -> (mean, min, max, std). Missing parameters are simply absent."""
    f: list[float] = []
    for p in PARAMS:
        f.extend(agg[p] if p in agg else (MISSING,) * 4)
    g = lambda p, i: agg[p][i] if p in agg else float("nan")  # noqa: E731
    rpm, mp, maf, load, tps = g("rpm", 0), g("map_kpa", 0), g("maf_gps", 0), g("engine_load_pct", 0), g("throttle_pct", 0)
    has_o2 = 1.0 if "o2_b1s1_v" in agg else 0.0
    d = [has_o2,
         maf / (rpm * mp + 1e-6) * 1e4 if not any(map(math.isnan, (maf, rpm, mp))) else MISSING,
         load / (mp + 1e-6) if not any(map(math.isnan, (load, mp))) else MISSING,
         g("rpm", 3) / (rpm + 1e-6) if not math.isnan(rpm) else MISSING,
         (agg["o2_b1s1_v"][2] - agg["o2_b1s1_v"][1]) if has_o2 else MISSING,
         (agg["coolant_temp_c"][2] - agg["coolant_temp_c"][1]) if "coolant_temp_c" in agg else MISSING,
         tps - load if not any(map(math.isnan, (tps, load))) else MISSING]
    return f + d


def aggregate_array(window) -> dict[str, tuple[float, float, float, float]]:
    """Training helper: window is a 2-D numpy array [n, len(PARAMS)] with NaN for missing; matches backend aggregate() (population std)."""
    import numpy as np
    out = {}
    for j, p in enumerate(PARAMS):
        x = window[:, j]
        x = x[~np.isnan(x)]
        if len(x):
            out[p] = (round(float(x.mean()), 3), float(x.min()), float(x.max()), round(float(x.std()), 3) if len(x) > 1 else 0.0)
    return out
