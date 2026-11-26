#!/usr/bin/env python3
"""Honest evaluation of fault models on DieselOBD. Writes ml/reports/dieselobd_eval.json.
Experiments: E0 vehicle fingerprinting, E1 official split (what the paper-style split measures), E2 leave-one-vehicle-out healthy-vs-faulty,
E3 cross-vehicle transfer of the only DTCs that occur on two vehicles (P0113, P0102)."""
import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score, f1_score, roc_auc_score
from sklearn.utils.class_weight import compute_sample_weight

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
win, stride = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ("20", "10")
df = pd.read_pickle(HERE / "work" / f"dieselobd_w{win}_s{stride}.pkl")
META = {"vehicle", "vehicle_no", "faulty", "official_split", "start_row"}
DTCS = sorted(c for c in df.columns if c[0] == "P" and c[1:].isdigit())
FEATS = [c for c in df.columns if c not in META and c not in DTCS]


def hgb(): return HistGradientBoostingClassifier(max_depth=6, learning_rate=0.08, max_iter=150, random_state=42)
def rf(): return RandomForestClassifier(n_estimators=200, min_samples_leaf=3, n_jobs=2, random_state=42)
MODELS = {"hist_gb": hgb, "random_forest": rf}


def fit(make, X, y):
    m = make()
    w = compute_sample_weight("balanced", y)
    try: m.fit(X, y, sample_weight=w)
    except TypeError: m.fit(X, y)
    return m


rep = {"window": int(win), "stride": int(stride), "n_windows": len(df), "n_features": len(FEATS), "dtcs": DTCS}
tr, te = df[df.official_split == "train"], df[df.official_split == "test"]

# E0 ---------------------------------------------------------------- can the model tell WHICH CAR it is? (official split)
rep["E0_vehicle_fingerprint"] = {}
for n, mk in MODELS.items():
    m = mk().fit(tr[FEATS], tr.vehicle_no)
    rep["E0_vehicle_fingerprint"][n] = round(float((m.predict(te[FEATS]) == te.vehicle_no).mean()), 4)

# E1 ---------------------------------------------------------------- official split, multi-label DTC + binary
rep["E1_official_split"] = {}
for n, mk in MODELS.items():
    per = {}
    for c in DTCS:
        m = fit(mk, tr[FEATS], tr[c]); p = m.predict(te[FEATS]); per[c] = round(float(f1_score(te[c], p, zero_division=0)), 4)
    mb = fit(mk, tr[FEATS], tr.faulty); pb = mb.predict(te[FEATS])
    rep["E1_official_split"][n] = {"per_dtc_f1": per, "macro_f1": round(float(np.mean(list(per.values()))), 4),
                                   "binary_balanced_acc": round(float(balanced_accuracy_score(te.faulty, pb)), 4)}

# E2 ---------------------------------------------------------------- leave-one-vehicle-out healthy vs faulty
rep["E2_leave_one_vehicle_out_binary"] = {}
for n, mk in MODELS.items():
    rows, allp, ally = {}, [], []
    for v in sorted(df.vehicle.unique()):
        a, b = df[df.vehicle != v], df[df.vehicle == v]
        m = fit(mk, a[FEATS], a.faulty); pr = m.predict_proba(b[FEATS])[:, 1]
        truth = int(b.faulty.iloc[0])
        rows[v] = {"true": "faulty" if truth else "healthy", "windows": len(b), "share_flagged_faulty": round(float((pr > 0.5).mean()), 3),
                   "correct_window_share": round(float(((pr > 0.5) == truth).mean()), 3)}
        allp.append(pr); ally.append(b.faulty.values)
    P, Y = np.concatenate(allp), np.concatenate(ally)
    rep["E2_leave_one_vehicle_out_binary"][n] = {"per_vehicle": rows, "pooled_balanced_acc": round(float(balanced_accuracy_score(Y, P > 0.5)), 4),
        "pooled_auc": round(float(roc_auc_score(Y, P)), 4),
        "vehicle_level_correct": f"{sum(r['correct_window_share'] > 0.5 for r in rows.values())}/{len(rows)}"}

# E3 ---------------------------------------------------------------- P0113/P0102 appear on two vehicles: train with one, test on the other
rep["E3_cross_vehicle_shared_dtc"] = {}
for n, mk in MODELS.items():
    out = {}
    for hold in ("peugeot_expert_2014", "citroen_berlingo_2014"):
        a, b = df[df.vehicle != hold], df[df.vehicle == hold]
        for c in ("P0113", "P0102"):
            m = fit(mk, a[FEATS], a[c]); p = m.predict(b[FEATS])
            out[f"{c} on {hold} (trained without it)"] = {"recall": round(float(p.mean()), 3)}
        hv = df[df.faulty == 0]                         # false-alarm rate on healthy cars with these two models
        out[f"false_alarm_on_healthy (model w/o {hold})"] = round(float(np.mean([fit(mk, a[FEATS], a["P0113"]).predict(hv[FEATS]).mean()])), 3)
    rep["E3_cross_vehicle_shared_dtc"][n] = out

(HERE / "reports").mkdir(exist_ok=True)
(HERE / "reports" / "dieselobd_eval.json").write_text(json.dumps(rep, indent=2))
print(json.dumps(rep, indent=1))
