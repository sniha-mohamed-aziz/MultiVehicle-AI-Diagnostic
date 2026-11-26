# ML

**Shipped model** (`train_sim_model.py` → `backend/app/ai/models/`): multi-label random forest on SIMULATED data (Wokwi ECU model + backend simulator), features defined once in
`backend/app/ai/features.py` (shared by training and serving, with a feature-list check at load time).
```bash
python ml/gen_sim_dataset.py 480      # 480 randomised Wokwi-model runs + 200 backend-sim runs -> ml/work/sim_runs.pkl
python ml/train_sim_model.py          # splits by run, prints metrics, writes the model + ml/reports/sim_model_eval.json
```
Metrics are in `ml/reports/sim_model_eval.json`. They hold **for the simulators only**. Notably: the model trained on the Wokwi model alone flags ~96 % of healthy backend-simulator
windows (the generators differ), so the shipped one is trained on both; P0217 recall is low (the coolant rise is slow); backend-sim test scores are perfect on the 3 faults that simulator contains (macro-F1 0.5 only because the other 3 have no positives) because
those scenarios are deterministic and not very diverse — do not read them as evidence of generalisation.

---
# Experiments on a real-vehicle dataset — DieselOBD (not used by the shipped model)

Dataset: *DieselOBD* (K. Lounis, H. Mekki, W. Hadjab), CC BY 4.0, copied unchanged to `datasets/external/dieselobd/` — **cite the authors** if you publish.

```bash
pip install -r ml/requirements.txt
python ml/prepare_dieselobd.py 20 10     # windows of 20 rows, stride 10 -> ml/work/*.pkl
python ml/evaluate_dieselobd.py          # -> ml/reports/dieselobd_eval.json
```

## What the files really contain (checked, not assumed)
* Train and test are each **8 contiguous blocks = 8 vehicles**, each block with one fixed DTC set; the test file is a later slice of the **same recordings**.
* Every DTC set belongs to **one** vehicle (only P0113/P0102 occur on two). Three fault-free vehicles; one of them has `P0000=0` (label inconsistency, treated as healthy).
* Units are imperial-looking (ECT 72–241 = °F, BARO 14.4 = psi, FRP in psi), unlike the README table. VSS/MAF units are ambiguous.
* 76 % of consecutive rows are exact repeats (slow PIDs are held), so row-level splits overstate everything.

## Results (window 20 rows, 15 208 windows, 60 features)
| Experiment | HistGB | RandomForest |
|---|---|---|
| E0 identify **which car** (official split) | 95.1 % | **99.8 %** |
| E1 official split, macro-F1 over 13 DTCs | 0.936 | 0.978 |
| E1 official split, healthy/faulty balanced acc. | 0.975 | 0.993 |
| **E2 leave-one-vehicle-out**, healthy/faulty AUC | **0.19** | **0.14** |
| E2 vehicles classified correctly (of 8) | 2 | 2 |
| E3 P0113/P0102 on the *other* vehicle that has them (recall) | 0–6 % | 0–1 % |

**Conclusion:** the high official-split scores measure vehicle fingerprinting, not fault detection. On an unseen vehicle the models are no better than
chance (AUC < 0.5: they learned "what car is this"), and two healthy cars are flagged 100 % faulty. With 8 vehicles, **no DTC classifier from this
dataset can be shown to generalise**, so none is wired into the app and the backend stays on the labelled DEMO rule provider.

## What would make a model defensible
1. More vehicles per fault (≥10–20 cars per code) or controlled fault injection on one car — own recordings with `scripts/obd_gateway.py`.
2. Per-vehicle baselines: anomaly detection against the same car's healthy recording (not a global classifier).
3. Evaluate only with leave-one-vehicle-out; report the vehicle-level, not window-level, result; calibrate before showing any confidence.
4. Convert units (°F→°C, psi→kPa) and settle VSS/MAF units before mixing with other sources.

---
# Option 2 — per-vehicle baseline anomaly detector (`vehicle_baseline.py`, `anomaly_dieselobd.py`)
Per vehicle, HistGB regressors learn each of 7 PIDs from the others on that car's healthy data; a 20-row window raises an alarm when a
residual exceeds the 99.5th percentile seen on a held-out healthy calibration slice. Explainable (names the PID), unit-agnostic.

Only the 3 fault-free vehicles can be evaluated (the 5 faulty cars have no healthy recording of themselves: **detection of their real DTCs is not measurable**).
False alarms are measured on real healthy data; sensitivity by **injecting synthetic sensor faults** into held-out healthy data.

| Protocol | healthy A / B / C false-alarm rate | mean |
|---|---|---|
| chronological (later trips unseen) — pessimistic | 46 % / 12 % / 87 % | **48 %** |
| interleaved 200-row chunks (same trips mixed) — optimistic | 4 % / 11 % / 15 % | **10 %** |

Detection of injected faults (interleaved protocol, mean of 3 cars, share of windows alarmed; the false-alarm floor is ~10 %):
battery voltage −0.5/−1/−2 V: **96 / 100 / 100 %** · IAT +5/+10/+20 °F: 73 / 79 / 99 % · MAP −10/−20/−40 %: 41 / 53 / 83 % ·
ECT +5/+10/+20 °F: 13 / 17 / 36 % · LOAD +10/+20/+40 %: 10 / 12 / 18 % · FRP −10/−20/−40 %: 15 / 16 / 18 % · MAF −10/−20/−40 %: 8 / 8 / 18 %.

**Verdict:** works for large electrical / intake-temperature / manifold-pressure shifts; blind to rail-pressure, MAF and load faults (the very sensors diesel
DTCs concern), and the false-alarm rate (10–48 %) is far too high for a product. Cause: the recordings are non-stationary (different trips, ambient
temperature, regimes) and tree regressors cannot extrapolate. Not wired into the app. Next steps if you continue: many trips per car for baselining,
regime-conditioned thresholds (idle / load bins), linear or physics-based residual models that extrapolate, and real faulty-vs-own-baseline recordings.
