"""The simulation-trained ML provider: loading, fallback, honesty fields, and end-to-end detection from the firmware stream
(runs use seeds that were NOT in the training set: training used 1000..1479)."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("sklearn")
from app.ai import registry  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.services import devices  # noqa: E402
from tests.conftest import OP, VIEW, make_vehicle  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import gateway_common as gc  # noqa: E402

TOK = "dev-ml-wokwi-token-0123456789"


@pytest.fixture()
def ml(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ai_provider", "ml")
    monkeypatch.setattr(s, "device_tokens", f"gw:wokwi:{TOK}")
    registry._ml.cache_clear()
    devices.reset()
    yield client
    registry._ml.cache_clear()


@pytest.fixture(scope="module")
def sim_exe(tmp_path_factory):
    if not shutil.which("g++"):
        pytest.skip("g++ not available")
    fw = ROOT / "firmware" / "wokwi"
    exe = tmp_path_factory.mktemp("sim") / "sim"
    subprocess.run(["g++", "-std=c++11", "-I", str(fw / "include"), str(fw / "src/ecu_model.cpp"), str(fw / "tools/sim_native.cpp"), "-o", str(exe), "-lm"], check=True)
    return exe


def stream_diag(client, monkeypatch, exe, script, seed, profile="petrol_1.6_i4", secs=100, fuel="Petrol"):
    out = subprocess.run([str(exe), "--seed", str(seed), "--seconds", str(secs), "--profile", profile, "--script", script], capture_output=True, text=True, check=True).stdout.splitlines()
    monkeypatch.setattr(gc.Sender, "_post", lambda self, b: client.post("/api/ingest/samples", json=b, headers={"X-Device-Token": self.token}).raise_for_status())
    snd = None
    for ln in out:
        rec = gc.parse_ecu_line(ln)
        if rec:
            snd = snd or gc.Sender("http://x", TOK, "ESP32-VECU-01", batch_size=20); snd.add(rec); snd.maybe_flush()
    snd.maybe_flush(force=True)
    v = make_vehicle(client, fuel=fuel, brand="Toyota", model="Corolla")
    r = client.post("/api/diagnostics/from-device", headers=OP, json={"vehicle_id": v["id"], "device_id": "ESP32-VECU-01", "window": 60})
    assert r.status_code == 201, r.text
    return r.json()


def test_provider_loads_and_reports_honestly(ml):
    h = ml.get("/api/health").json()
    assert h["ai_provider"] == "sim-fault-rf-v1" and h["ai_mode"] == "MODEL"
    p = registry.get_ai_provider()
    assert p.meta["validated_on_real_vehicles"] is False and "SIMULATED" in p.meta["trained_on"]


def test_fallback_to_rules_when_model_missing(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_provider", "ml")
    import app.ai.ml_provider as mp
    monkeypatch.setattr(mp, "MODEL_DIR", Path("/nonexistent"))
    registry._ml.cache_clear()
    assert registry.get_ai_provider().name.startswith("mock")
    assert client.get("/api/health").json()["ai_mode"] == "DEMO"          # health reflects what is actually used
    registry._ml.cache_clear()


@pytest.mark.parametrize("fault,script,rule_or_ml", [
    ("P0115", "0:start;0:mode cruise;5:fault P0115", "ml_P0115"),
    ("P0101", "0:start;0:mode cruise;5:fault P0101", "ml_P0101"),
    ("P0120", "0:start;0:mode cruise;5:fault P0120", "ml_P0120"),
    ("P0300", "0:start;0:mode idle;5:fault P0300", "rough_idle"),
    ("P0171", "0:start;0:mode idle;5:fault P0171", "lean_mixture"),
])
def test_end_to_end_detection_on_unseen_runs(ml, monkeypatch, sim_exe, fault, script, rule_or_ml):
    d = stream_diag(ml, monkeypatch, sim_exe, script, seed=9001)
    ai = d["ai_result"]
    assert ai["mode"] == "MODEL" and ai["is_trained_model"] is True and ai["confidence"] is None
    assert any("ONLY on simulated data" in lim["en"] for lim in ai["limitations"])
    ids = {f["id"]: f for f in ai["faults"]}
    hit = ids.get(rule_or_ml) or ids.get(f"dtc_{fault}")
    assert hit is not None, (fault, list(ids))
    assert any(e["parameter"] == "ml_score" for f in ai["faults"] for e in f["evidence"] if fault in f["related_dtc"]), "ML evidence missing"


def test_no_false_alarm_on_healthy_stream(ml, monkeypatch, sim_exe):
    d = stream_diag(ml, monkeypatch, sim_exe, "0:start;0:mode idle;30:mode cruise", seed=9002, secs=120)
    assert d["fault_count"] == 0, [f["id"] for f in d["ai_result"]["faults"]]


def test_short_window_falls_back_to_rules_with_note(ml):
    v = make_vehicle(ml, fuel="Petrol", brand="Toyota", model="Corolla")
    s = [{"rpm": 800 + i, "coolant_temp_c": 90, "engine_load_pct": 20, "speed_kmh": 0, "throttle_pct": 4, "maf_gps": 4.5, "map_kpa": 35} for i in range(8)]
    r = ml.post("/api/diagnostics/", headers=OP, json={"vehicle_id": v["id"], "data_source": "simulated", "samples": s}).json()
    assert any("too short" in lim["en"] for lim in r["ai_result"]["limitations"])


def test_simulated_backend_scenarios_with_ml(ml):
    v = make_vehicle(ml, fuel="Petrol", brand="Toyota", model="Corolla")
    for sc, expect in (("overheating", "coolant_overtemp"), ("rough_idle", "rough_idle"), ("lean_mixture", "lean_mixture")):
        samples = [ml.get(f"/api/simulation/readings", params={"scenario": sc, "seq": i, "fuel_type": "Petrol"}, headers=VIEW).json()["readings"] for i in range(60)]
        r = ml.post("/api/diagnostics/", headers=OP, json={"vehicle_id": v["id"], "data_source": "simulated", "scenario": sc, "samples": samples}).json()
        assert expect in {f["id"] for f in r["ai_result"]["faults"]}, sc
