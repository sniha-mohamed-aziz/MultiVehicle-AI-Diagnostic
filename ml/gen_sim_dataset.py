#!/usr/bin/env python3
"""Generate many randomised labelled runs from (a) the firmware's Wokwi ECU model and (b) the backend's simulated scenarios.
Output: ml/work/sim_runs.pkl. SYNTHETIC data only."""
import pickle
import random
import subprocess
import sys
import tempfile
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "backend"))
from app.ai.features import PARAMS  # noqa: E402
from app.services.simulation import generate_sample  # noqa: E402

FAULTS = ["P0300", "P0171", "P0115", "P0101", "P0217", "P0120"]
PROFILES = ["petrol_1.6_i4", "petrol_1.0_i3", "diesel_2.0_i4"]
MODES = ["idle", "accel", "cruise", "decel", "auto"]
N_RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 480


def build_exe() -> Path:
    fw = ROOT / "firmware" / "wokwi"
    exe = Path(tempfile.mkdtemp()) / "sim"
    subprocess.run(["g++", "-std=c++11", "-O2", "-I", str(fw / "include"), str(fw / "src/ecu_model.cpp"), str(fw / "tools/sim_native.cpp"), "-o", str(exe), "-lm"], check=True)
    return exe


def random_script(r: random.Random, secs: int) -> tuple[str, str]:
    cmds = ["0:start", f"0:mode {r.choice(['idle', 'cruise', 'auto'])}"]
    if r.random() < 0.3:
        cmds.append(f"0:ambient {r.randint(-5, 42)}")
    if r.random() < 0.15:
        cmds.append("5:mode hot")
    t = r.randint(8, 25)
    while t < secs - 10:
        cmds.append(f"{t}:mode {r.choice(MODES)}")
        t += r.randint(15, 45)
    k = r.choices([0, 1, 2, 3], [0.30, 0.45, 0.18, 0.07])[0]          # number of injected DTC faults
    for f in r.sample(FAULTS, k):
        on = r.randint(5, secs // 2)
        cmds.append(f"{on}:fault {f}")
        if r.random() < 0.25:
            cmds.append(f"{min(secs - 5, on + r.randint(30, 80))}:fault {f} off")
    if r.random() < 0.12:
        cmds.append(f"{r.randint(5, secs // 2)}:fault {r.choice(['noise', 'batt'])}")      # abnormal readings WITHOUT a DTC (hard negatives)
    return ";".join(cmds), ""


def one_run(args):
    exe, seed = args
    r = random.Random(seed)
    secs = r.randint(120, 240)
    profile = r.choice(PROFILES)
    script, _ = random_script(r, secs)
    out = subprocess.run([str(exe), "--seed", str(seed), "--seconds", str(secs), "--profile", profile, "--script", script], capture_output=True, text=True, check=True).stdout
    X, Y = [], []
    for ln in out.splitlines():
        if not ln.startswith("{"):
            continue
        o = json.loads(ln)
        if o["state"] == "off" or o["state"] == "cranking":
            continue
        rd = o["readings"]
        X.append([np.nan if rd.get(p) is None else rd[p] for p in PARAMS])
        act = set(o["ground_truth"]["faults"])
        Y.append([int(f in act) for f in FAULTS] + [int(bool(act & {"NOISE", "BATT"}))])
    return {"source": "wokwi", "seed": seed, "profile": profile, "script": script, "X": np.array(X, float), "Y": np.array(Y, int)}


def backend_runs(n: int):
    runs = []
    labels = {"normal": [], "overheating": ["P0217"], "lean_mixture": ["P0171"], "rough_idle": ["P0300"]}
    r = random.Random(7)
    for i in range(n):
        sc = r.choice(list(labels))
        fuel = r.choice(["Petrol", "Diesel"]) if sc != "lean_mixture" else "Petrol"
        L = r.randint(60, 120)
        # NOTE: backend scenarios are deterministic per (scenario, seq); runs differ by their seq offset
        off = r.randint(0, 400)
        X = np.array([[np.nan if (v := generate_sample(sc, off + s, fuel)[p]) is None else v for p in PARAMS] for s in range(L)], float)
        y = [int(f in labels[sc]) for f in FAULTS] + [0]
        runs.append({"source": "backend_sim", "seed": 100000 + i, "profile": f"backend:{sc}:{fuel}", "script": sc, "X": X, "Y": np.tile(y, (L, 1))})
    return runs


if __name__ == "__main__":
    exe = build_exe()
    with ThreadPoolExecutor(2) as ex:
        runs = list(ex.map(one_run, [(exe, 1000 + i) for i in range(N_RUNS)]))
    runs += backend_runs(200)
    (HERE / "work").mkdir(exist_ok=True)
    pickle.dump({"faults": FAULTS + ["ABNORMAL_NO_DTC"], "params": PARAMS, "runs": runs}, open(HERE / "work" / "sim_runs.pkl", "wb"))
    n = sum(len(r["X"]) for r in runs)
    print(f"{len(runs)} runs, {n} rows;", {k: int(sum(r["Y"][:, i].any() for r in runs)) for i, k in enumerate(FAULTS + ['ABNORMAL'])})
