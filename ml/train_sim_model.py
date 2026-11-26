#!/usr/bin/env python3
"""Train + honestly evaluate the multi-label fault model on SIMULATED data, export it for the backend.
Splits are by RUN (seed), never by window. Reports transfer between the two simulators and to an unseen vehicle profile."""
import hashlib
import json
import pickle
import random
import sys
import warnings
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import precision_recall_fscore_support

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "backend"))
from app.ai.features import aggregate_array, feature_names, featurize  # noqa: E402

data = pickle.load(open(HERE / "work" / "sim_runs.pkl", "rb"))
LABELS = data["faults"][:-1]            # 6 DTC faults (the 7th column flags NOISE/BATT: used only to report false alarms)
K = len(LABELS)
rnd = random.Random(11)


def windows(runs, per_run=14, lo=30, hi=120):
    X, Y, M = [], [], []
    for r in runs:
        n = len(r["X"])
        for _ in range(per_run):
            L = rnd.randint(lo, min(hi, n))
            s = rnd.randint(0, n - L)
            y = r["Y"][s:s + L]
            frac = y.mean(axis=0)
            if any(0.0 < frac[i] < 0.8 for i in range(K)):
                continue                                    # fault switched on/off inside the window: ambiguous label, skipped
            X.append(featurize(aggregate_array(r["X"][s:s + L])))
            Y.append([int(frac[i] >= 0.8) for i in range(K)])
            M.append((r["source"], r["profile"], int(frac[K] >= 0.8)))
    return np.array(X, float), np.array(Y, int), M


wk = [r for r in data["runs"] if r["source"] == "wokwi"]
bk = [r for r in data["runs"] if r["source"] == "backend_sim"]
rnd.shuffle(wk); rnd.shuffle(bk)
def split(rs): a, b = int(len(rs) * .70), int(len(rs) * .85); return rs[:a], rs[a:b], rs[b:]
wk_tr, wk_va, wk_te = split(wk); bk_tr, bk_va, bk_te = split(bk)


def fit(Xtr, Ytr):
    m = RandomForestClassifier(n_estimators=150, min_samples_leaf=5, max_features="sqrt", class_weight="balanced_subsample", n_jobs=2, random_state=0)
    return m.fit(Xtr, Ytr)


def proba(m, X):
    return np.column_stack([p[:, 1] if p.shape[1] == 2 else np.zeros(len(X)) for p in m.predict_proba(X)])


def best_thresholds(P, Y):
    th = []
    for i in range(K):
        grid = np.linspace(0.15, 0.9, 31)
        f = [precision_recall_fscore_support(Y[:, i], P[:, i] >= t, average="binary", zero_division=0)[2] for t in grid]
        th.append(float(grid[int(np.argmax(f))]))
    return th


def report(P, Y, M, th, name):
    out = {"n_windows": int(len(Y)), "per_fault": {}}
    for i, c in enumerate(LABELS):
        p, r, f, _ = precision_recall_fscore_support(Y[:, i], P[:, i] >= th[i], average="binary", zero_division=0)
        out["per_fault"][c] = {"precision": round(float(p), 3), "recall": round(float(r), 3), "f1": round(float(f), 3), "positives": int(Y[:, i].sum())}
    out["macro_f1"] = round(float(np.mean([v["f1"] for v in out["per_fault"].values()])), 3)
    pred = P >= np.array(th)
    healthy = (Y.sum(axis=1) == 0) & np.array([m[2] == 0 for m in M])
    abn = np.array([m[2] == 1 for m in M]) & (Y.sum(axis=1) == 0)
    out["false_alarm_rate_healthy_windows"] = round(float(pred[healthy].any(axis=1).mean()), 3) if healthy.any() else None
    out["false_alarm_rate_abnormal_no_dtc_windows"] = round(float(pred[abn].any(axis=1).mean()), 3) if abn.any() else None
    out["exact_match_all_labels"] = round(float((pred == Y.astype(bool)).all(axis=1).mean()), 3)
    print(f"[{name}] windows={len(Y)} macro_F1={out['macro_f1']} FA(healthy)={out['false_alarm_rate_healthy_windows']} FA(abnormal)={out['false_alarm_rate_abnormal_no_dtc_windows']}")
    for c, v in out["per_fault"].items():
        print(f"    {c}: P={v['precision']} R={v['recall']} F1={v['f1']} (n+={v['positives']})")
    return out


def demo_baseline(runs_te):
    """Run the existing DEMO rule provider on the same kind of windows (it can only name P0217/P0171/P0300 from sensors)."""
    from app.ai.mock_provider import MockRuleProvider
    from app.schemas.ai import AIRequest, SensorStat, VehicleContext
    prov = MockRuleProvider(); X, Y, M = windows(runs_te)
    # re-window to keep raw aggregates: do it directly
    preds, ys = [], []
    r2 = random.Random(5)
    for r in runs_te:
        n = len(r["X"])
        for _ in range(14):
            L = r2.randint(30, min(120, n)); s = r2.randint(0, n - L); y = r["Y"][s:s + L].mean(axis=0)
            if any(0.0 < y[i] < 0.8 for i in range(K)): continue
            ag = aggregate_array(r["X"][s:s + L])
            req = AIRequest(vehicle=VehicleContext(brand="x", model="y", year=2020, fuel_type="Petrol" if "o2_b1s1_v" in ag else "Diesel", engine_type="x", displacement_cc=1600, cylinders=4),
                            samples=[], aggregates={k: SensorStat(mean=v[0], min=v[1], max=v[2], std=v[3], count=len(r["X"][s:s + L]), unit="") for k, v in ag.items()}, dtc_codes=[], data_source="simulated")
            ids = {f.id for f in prov.analyze(req).faults}
            preds.append([int(x) for x in (("rough_idle" in ids), ("lean_mixture" in ids), 0, 0, ("coolant_overtemp" in ids), 0)])
            ys.append([int(y[i] >= 0.8) for i in range(K)])
    P, Y = np.array(preds), np.array(ys)
    out = {}
    for i, c in enumerate(LABELS):
        p, r, f, _ = precision_recall_fscore_support(Y[:, i], P[:, i], average="binary", zero_division=0)
        out[c] = {"precision": round(float(p), 3), "recall": round(float(r), 3), "f1": round(float(f), 3)}
    out["macro_f1"] = round(float(np.mean([v["f1"] for v in out.values()])), 3)
    return out


R = {"data": {"wokwi_runs": len(wk), "backend_sim_runs": len(bk), "rows": int(sum(len(r["X"]) for r in data["runs"]))}, "sklearn": sklearn.__version__}

# --- main model: Wokwi + backend simulator, split by run
Xtr, Ytr, _ = windows(wk_tr + bk_tr); Xva, Yva, _ = windows(wk_va + bk_va)
model = fit(Xtr, Ytr); th = best_thresholds(proba(model, Xva), Yva)
Xte, Yte, Mte = windows(wk_te); R["test_wokwi_unseen_runs"] = report(proba(model, Xte), Yte, Mte, th, "TEST wokwi unseen runs")
Xte2, Yte2, Mte2 = windows(bk_te); R["test_backend_sim_unseen_runs"] = report(proba(model, Xte2), Yte2, Mte2, th, "TEST backend-sim unseen runs")

# --- transfer: trained ONLY on Wokwi, tested on the backend simulator (different generator)
Xw, Yw, _ = windows(wk_tr); Xwv, Ywv, _ = windows(wk_va); mT = fit(Xw, Yw); thT = best_thresholds(proba(mT, Xwv), Ywv)
Xb, Yb, Mb = windows(bk); R["transfer_wokwi_only_to_backend_sim"] = report(proba(mT, Xb), Yb, Mb, thT, "TRANSFER wokwi-only -> backend sim")

# --- unseen vehicle profile
tr_p = [r for r in wk_tr + wk_va if r["profile"] != "petrol_1.0_i3"]; te_p = [r for r in wk if r["profile"] == "petrol_1.0_i3"]
Xp, Yp, _ = windows(tr_p); mP = fit(Xp, Yp); thP = best_thresholds(proba(mP, Xva), Yva)
Xq, Yq, Mq = windows(te_p); R["held_out_profile_petrol_1.0_i3"] = report(proba(mP, Xq), Yq, Mq, thP, "HELD-OUT PROFILE petrol_1.0_i3")

R["baseline_demo_rules_on_wokwi_test"] = demo_baseline(wk_te); print("DEMO rules baseline:", R["baseline_demo_rules_on_wokwi_test"])

# --- export (final model refit on train+val)
final = fit(np.vstack([Xtr, Xva]), np.vstack([Ytr, Yva]))
out_dir = ROOT / "backend" / "app" / "ai" / "models"; out_dir.mkdir(parents=True, exist_ok=True)
joblib.dump(final, out_dir / "sim_fault_rf.joblib", compress=3)
digest = hashlib.sha256(open(HERE / "work" / "sim_runs.pkl", "rb").read()).hexdigest()[:16]
meta = {"name": "sim-fault-rf-v1", "labels": LABELS, "thresholds": dict(zip(LABELS, [round(t, 3) for t in th])), "features": feature_names(),
        "sklearn": sklearn.__version__, "trained_on": "SIMULATED data only: firmware Wokwi ECU model + backend simulation scenarios",
        "training_data_sha256_16": digest, "metrics": {k: v for k, v in R.items() if k not in ("data", "sklearn")}, "data": R["data"],
        "validated_on_real_vehicles": False}
(out_dir / "sim_fault_rf.json").write_text(json.dumps(meta, indent=2))
(HERE / "reports").mkdir(exist_ok=True); (HERE / "reports" / "sim_model_eval.json").write_text(json.dumps(R, indent=2))
print("exported", (out_dir / "sim_fault_rf.joblib").stat().st_size // 1024, "KB")
