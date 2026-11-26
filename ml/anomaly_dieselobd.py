#!/usr/bin/env python3
"""Evaluate the per-vehicle baseline detector on the 3 fault-free DieselOBD vehicles (the only ones with a healthy recording).
Chronological split per vehicle: 60 % baseline | 20 % calibration | 20 % evaluation.
 - false alarms are measured on REAL healthy evaluation data;
 - sensitivity is measured by INJECTING synthetic sensor faults (offsets/scales) into the evaluation data - controlled, not real faults.
The 5 faulty vehicles have no healthy recording of themselves, so detection of their real DTCs is NOT measurable here."""
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from prepare_dieselobd import load_raw
from vehicle_baseline import ALL, VehicleBaseline

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
raw = load_raw()
raw = raw.sort_values(["vehicle_no", "official_split", "row"], key=lambda s: s.map({"train": 0, "test": 1}) if s.name == "official_split" else s)

INJECT = {  # name: (pid, kind, magnitudes)  kind: scale = x*(1+m), shift_frac = x + m*std(pid), 
    "MAF_low (dirty/failed MAF)": ("MAF", "scale", [-0.1, -0.2, -0.4]),
    "MAP_low (boost/leak)": ("MAP", "scale", [-0.1, -0.2, -0.4]),
    "FRP_low (rail pressure loss)": ("FRP", "scale", [-0.1, -0.2, -0.4]),
    "LOAD_high": ("LOAD_PCT", "scale", [0.1, 0.2, 0.4]),
    "VPWR_drop (charging)": ("VPWR", "shift", [-0.5, -1.0, -2.0]),     # volts
    "IAT_bias": ("IAT", "shift", [5.0, 10.0, 20.0]),                    # native units of the file (degF)
    "ECT_bias": ("ECT", "shift", [5.0, 10.0, 20.0]),
}
import sys
PROTOCOL = sys.argv[1] if len(sys.argv) > 1 else "chronological"     # chronological (pessimistic) | interleaved (optimistic)
rep = {"protocol": PROTOCOL, "split": "60/20/20 per vehicle; chronological = later part is evaluated, interleaved = 200-row chunks assigned round-robin", "vehicles": {}}
agg_fa, agg_det = [], {}
for no in sorted(raw[raw.faulty == 0].vehicle_no.unique()):
    v = raw[raw.vehicle_no == no].reset_index(drop=True)
    n = len(v); a, b = int(n * .6), int(n * .8)
    if PROTOCOL == "chronological":
        base, cal, ev = v.iloc[:a], v.iloc[a:b], v.iloc[b:]
    else:
        ch = (np.arange(n) // 200) % 5                                  # 5 chunks cycle: 0,1,2 baseline | 3 calibration | 4 evaluation
        base, cal, ev = v[ch <= 2], v[ch == 3], v[ch == 4]
    det = VehicleBaseline().fit(base, cal)
    sc = det.score(ev); fa = float((sc > 1).any(axis=1).mean())
    out = {"rows": n, "eval_windows": len(sc), "false_alarm_rate": round(fa, 4), "per_target_false_alarm": {t: round(float((sc[t] > 1).mean()), 4) for t in sc.columns}, "injected": {}}
    agg_fa.append(fa)
    for name, (pid, kind, mags) in INJECT.items():
        out["injected"][name] = {}
        for m in mags:
            e2 = ev.copy()
            e2[pid] = e2[pid] * (1 + m) if kind == "scale" else e2[pid] + m
            s2 = det.score(e2); hit = (s2 > 1).any(axis=1)
            culprit = (s2.idxmax(axis=1) == pid)[hit].mean() if hit.any() else 0.0
            out["injected"][name][str(m)] = {"detected_windows": round(float(hit.mean()), 3), "culprit_named_when_alarm": round(float(culprit), 3)}
            agg_det.setdefault((name, m), []).append(float(hit.mean()))
    rep["vehicles"][v.vehicle.iloc[0]] = out
rep["mean_false_alarm_rate"] = round(float(np.mean(agg_fa)), 4)
rep["mean_detection"] = {f"{k[0]} @ {k[1]}": round(float(np.mean(x)), 3) for k, x in agg_det.items()}
(HERE / "reports").mkdir(exist_ok=True)
(HERE / "reports" / f"dieselobd_anomaly_{PROTOCOL}.json").write_text(json.dumps(rep, indent=2))
print("false alarm per vehicle:", {k: v["false_alarm_rate"] for k, v in rep["vehicles"].items()}, "mean", rep["mean_false_alarm_rate"])
for k, x in rep["mean_detection"].items(): print(f"  {k:42s} {x}")
