#!/usr/bin/env python3
"""DieselOBD (Lounis, Mekki, Hadjab; CC BY 4.0) -> windowed feature table with a reconstructed vehicle id.

Facts established from the files (see ml/README.md):
  * train and test are each 8 CONTIGUOUS blocks, one per vehicle, in the same order; every block carries one fixed DTC set.
  * blocks 2, 4, 8 have no DTC (the 3 fault-free vehicles); block 4 has P0000=0 as well (labelling inconsistency) -> treated as healthy.
  * values are in IMPERIAL-looking units (ECT 72-241 -> degF, BARO 14.4 -> psi, FRP in psi), unlike the README table.
The vehicle id is therefore derived from block order, and is the ONLY safe grouping key for evaluation."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "datasets" / "external" / "dieselobd"
PIDS = ["LOAD_PCT", "ECT", "MAP", "RPM", "VSS", "IAT", "MAF", "FRP", "BARO", "VPWR", "AAT"]
VEHICLES = {1: "kia_sportage_2017", 2: "healthy_A", 3: "citroen_berlingo_2014", 4: "healthy_B", 5: "peugeot_2008_2022",
            6: "chevrolet_captiva_2011", 7: "peugeot_expert_2014", 8: "healthy_C"}   # healthy_* = Rodius / 308 / Fiesta in unknown order
DTC_OF = {1: ["P0403", "P0404", "P2015", "P2009"], 3: ["P0113", "P0102", "P2562"], 5: ["P0562"], 6: ["P0107", "P0069", "P0089"],
          7: ["P0113", "P0102", "P0234", "P0406"]}


def load_raw() -> pd.DataFrame:
    parts = []
    for split, f in (("train", "MASTER_TRAIN_X.xlsx"), ("test", "MASTER_TEST_X.xlsx")):
        d = pd.read_excel(SRC / f)
        codes = [c for c in d.columns if c.startswith("P")]
        combo = d[codes].apply(lambda r: ",".join(c for c in codes if r[c] > 0), axis=1)
        d["block"] = (combo != combo.shift()).cumsum()
        assert d["block"].max() == 8, f"{f}: expected 8 contiguous vehicle blocks, got {d['block'].max()}"
        d["vehicle_no"], d["official_split"] = d["block"], split
        d["row"] = np.arange(len(d))
        parts.append(d)
    df = pd.concat(parts, ignore_index=True)
    df["vehicle"] = df["vehicle_no"].map(VEHICLES)
    df["faulty"] = df["vehicle_no"].isin(DTC_OF).astype(int)
    # consistency check against the README: the DTC columns of each block must equal the documented list
    for no, codes in DTC_OF.items():
        sub = df[df.vehicle_no == no]
        got = sorted(c for c in sub.columns if c.startswith("P") and c != "P0000" and sub[c].gt(0).all())
        assert got == sorted(codes), (no, got, codes)
    return df


def window_features(df: pd.DataFrame, win: int, stride: int) -> pd.DataFrame:
    """Windows never cross a vehicle/split boundary. Features: mean/std/min/max/slope per PID + physical ratios."""
    out = []
    for (veh, split), g in df.groupby(["vehicle", "official_split"], sort=False):
        a = g[PIDS].to_numpy(float)
        for s in range(0, len(a) - win + 1, stride):
            w = a[s:s + win]
            f = {}
            for j, p in enumerate(PIDS):
                x = w[:, j]
                f[f"{p}_mean"], f[f"{p}_std"], f[f"{p}_min"], f[f"{p}_max"] = x.mean(), x.std(), x.min(), x.max()
                f[f"{p}_slope"] = (x[-1] - x[0]) / (win - 1)
            m = {p: w[:, j].mean() for j, p in enumerate(PIDS)}
            f["MAP_minus_BARO"] = m["MAP"] - m["BARO"]
            f["MAF_per_RPM"] = m["MAF"] / (m["RPM"] + 1e-9)
            f["LOAD_per_RPM"] = m["LOAD_PCT"] / (m["RPM"] + 1e-9)
            f["IAT_minus_AAT"] = m["IAT"] - m["AAT"]
            f["FRP_per_LOAD"] = m["FRP"] / (m["LOAD_PCT"] + 1.0)
            f.update(vehicle=veh, vehicle_no=int(g["vehicle_no"].iloc[0]), faulty=int(g["faulty"].iloc[0]), official_split=split, start_row=int(g["row"].iloc[s]))
            for c in sorted({c for v in DTC_OF.values() for c in v}):
                f[c] = int(c in DTC_OF.get(int(g["vehicle_no"].iloc[0]), []))
            out.append(f)
    return pd.DataFrame(out)


if __name__ == "__main__":
    win, stride = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (20, 10)
    raw = load_raw()
    feats = window_features(raw, win, stride)
    path = HERE / "work" / f"dieselobd_w{win}_s{stride}.pkl"
    path.parent.mkdir(exist_ok=True)
    feats.to_pickle(path)
    print(f"{len(raw)} rows -> {len(feats)} windows (win={win}, stride={stride}) -> {path}")
    print(feats.groupby(["vehicle", "official_split"]).size().unstack().to_string())
