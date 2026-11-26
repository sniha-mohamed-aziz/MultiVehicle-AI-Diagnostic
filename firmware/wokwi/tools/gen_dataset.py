#!/usr/bin/env python3
"""Generate reproducible labelled datasets from the firmware's physics model (host build, no hardware needed).
Output: datasets/wokwi/<name>.jsonl (one ECU sample per line, same schema the ESP32 emits, incl. ground_truth) + manifest.json.
These are SYNTHETIC data from a software model, not measurements from vehicles."""
import hashlib, json, shutil, subprocess, sys, tempfile
from pathlib import Path

fw = Path(__file__).resolve().parent.parent
out_dir = fw.parent.parent / "datasets" / "wokwi"
out_dir.mkdir(parents=True, exist_ok=True)

SCEN = {  # name: (seconds, profile, script)
    "normal_idle":        (90,  "petrol_1.6_i4", "0:start;0:mode idle"),
    "normal_drive_cycle": (180, "petrol_1.6_i4", "0:start;10:mode accel;25:mode cruise;90:mode decel;130:mode idle;150:mode auto"),
    "hot_day_no_fault":   (180, "petrol_1.6_i4", "0:start;0:mode hot"),
    "fault_p0300_idle":   (90,  "petrol_1.6_i4", "0:start;0:mode idle;15:fault P0300"),
    "fault_p0171_idle":   (90,  "petrol_1.6_i4", "0:start;0:mode idle;15:fault P0171"),
    "fault_p0115_cruise": (90,  "petrol_1.6_i4", "0:start;5:mode cruise;20:fault P0115"),
    "fault_p0101_cruise": (90,  "petrol_1.6_i4", "0:start;5:mode cruise;20:fault P0101"),
    "fault_p0217_cruise": (180, "petrol_1.6_i4", "0:start;5:mode cruise;30:fault P0217"),
    "fault_p0120_cruise": (90,  "petrol_1.6_i4", "0:start;5:mode cruise;20:fault P0120"),
    "multi_p0300_p0171":  (120, "petrol_1.6_i4", "0:start;0:mode idle;15:fault P0300;30:fault P0171"),
    "multi_p0101_p0171_p0120": (120, "petrol_1.6_i4", "0:start;5:mode cruise;20:fault P0101;35:fault P0171;50:fault P0120"),
    "diesel_normal":      (120, "diesel_2.0_i4", "0:start;5:mode cruise"),
    "diesel_p0217":       (180, "diesel_2.0_i4", "0:start;5:mode cruise;30:fault P0217"),
}

tmp = Path(tempfile.mkdtemp())
exe = tmp / "sim_native"
subprocess.run(["g++", "-std=c++11", "-O1", "-I", str(fw / "include"), str(fw / "src/ecu_model.cpp"), str(fw / "tools/sim_native.cpp"), "-o", str(exe), "-lm"], check=True)
manifest = {"generator": "firmware/wokwi/tools/gen_dataset.py", "synthetic": True, "seed": 1, "sample_period_ms": 500, "files": {}}
for name, (secs, profile, script) in SCEN.items():
    res = subprocess.run([str(exe), "--seed", "1", "--seconds", str(secs), "--profile", profile, "--script", script], capture_output=True, text=True, check=True)
    lines = [l for l in res.stdout.splitlines() if l.startswith("{")]
    for l in lines: json.loads(l)      # every line must be valid JSON
    data = "\n".join(lines) + "\n"
    (out_dir / f"{name}.jsonl").write_text(data)
    gt = sorted({f for l in lines for f in json.loads(l)["ground_truth"]["faults"]})
    dtc = sorted({c for l in lines for c in json.loads(l)["dtc"]})
    manifest["files"][name] = {"samples": len(lines), "profile": profile, "script": script, "injected_faults": gt, "dtc_stored": dtc, "sha256": hashlib.sha256(data.encode()).hexdigest()}
(out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
shutil.rmtree(tmp)
print(f"wrote {len(SCEN)} datasets to {out_dir}")
for n, m in manifest["files"].items(): print(f"  {n:28s} {m['samples']:4d} samples  faults={m['injected_faults']} dtc={m['dtc_stored']}")
