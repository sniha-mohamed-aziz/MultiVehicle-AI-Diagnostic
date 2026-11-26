"""Per-vehicle anomaly detector: learns the physical relations between PIDs on ONE vehicle's healthy recording, then flags windows whose
residuals leave the range seen when healthy. Unit-agnostic (everything is learned per vehicle) and explainable (names the PID that drifted).
It detects "this car no longer behaves like itself"; it does NOT name a DTC."""
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

TARGETS = ["LOAD_PCT", "MAP", "MAF", "FRP", "VPWR", "IAT", "ECT"]
ALL = ["LOAD_PCT", "ECT", "MAP", "RPM", "VSS", "IAT", "MAF", "FRP", "BARO", "VPWR", "AAT"]


@dataclass
class VehicleBaseline:
    targets: list = field(default_factory=lambda: list(TARGETS))
    window: int = 20
    stride: int = 10
    quantile: float = 0.995          # per-target alarm threshold on |window-mean residual| measured on a held-out healthy calibration part
    models: dict = field(default_factory=dict)
    scale: dict = field(default_factory=dict)
    thr: dict = field(default_factory=dict)

    def _resid(self, df: pd.DataFrame) -> pd.DataFrame:
        r = {}
        for t in self.targets:
            X = df[[c for c in ALL if c != t]]
            r[t] = df[t].to_numpy(float) - self.models[t].predict(X)
        return pd.DataFrame(r)

    def _wmean(self, r: pd.DataFrame) -> np.ndarray:
        a = r.to_numpy(float)
        return np.array([a[s:s + self.window].mean(axis=0) for s in range(0, len(a) - self.window + 1, self.stride)])

    def fit(self, baseline: pd.DataFrame, calibration: pd.DataFrame) -> "VehicleBaseline":
        """baseline: healthy rows used to learn the relations; calibration: LATER healthy rows used only to set thresholds."""
        for t in self.targets:
            m = HistGradientBoostingRegressor(max_depth=5, max_iter=120, learning_rate=0.08, random_state=0)
            m.fit(baseline[[c for c in ALL if c != t]], baseline[t])
            self.models[t] = m
        w = np.abs(self._wmean(self._resid(calibration)))
        for i, t in enumerate(self.targets):
            self.thr[t] = float(np.quantile(w[:, i], self.quantile)) + 1e-9
            self.scale[t] = float(np.median(w[:, i])) + 1e-9
        return self

    def score(self, df: pd.DataFrame) -> pd.DataFrame:
        """Per window: ratio |mean residual| / threshold for each target. > 1 on any target = alarm."""
        w = np.abs(self._wmean(self._resid(df)))
        return pd.DataFrame(w / np.array([self.thr[t] for t in self.targets]), columns=self.targets)

    def alarms(self, df: pd.DataFrame) -> pd.Series:
        return (self.score(df) > 1.0).any(axis=1)
