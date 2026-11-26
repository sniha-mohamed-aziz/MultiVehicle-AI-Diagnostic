"""Device ingestion: token auth, buffering, provenance gating, from-device diagnostics, and a full replay of the
firmware model's JSON stream through the real gateway code into the backend."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.services import devices
from tests.conftest import OP, VIEW, make_vehicle

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import gateway_common as gc  # noqa: E402

TOK_W = "dev-wokwi-token-0123456789"
TOK_E = "dev-emulator-token-0123456789"


@pytest.fixture()
def dev(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "device_tokens", f"wokwi-gw:wokwi:{TOK_W},emu:obd_emulator:{TOK_E}")
    devices.reset()
    return client


def H(tok):
    return {"X-Device-Token": tok}


def batch(n=10, device_id="ESP32-VECU-01", **kw):
    s = [{"rpm": 800 + i, "coolant_temp_c": 90.0, "engine_load_pct": 25, "speed_kmh": 0, "throttle_pct": 4, "maf_gps": 4.5,
          "map_kpa": 35, "fuel_pressure_kpa": 380, "o2_b1s1_v": 0.45, "o2_b1s2_v": 0.6, "iat_c": 25, "battery_v": 14.1, "seq": i, "uptime_ms": i * 500}
         for i in range(n)]
    return {"device_id": device_id, "samples": s, **kw}


def test_ingest_requires_valid_token(dev):
    assert dev.post("/api/ingest/samples", json=batch()).status_code == 401
    assert dev.post("/api/ingest/samples", json=batch(), headers=H("nope")).status_code == 401
    assert dev.post("/api/ingest/samples", json={}, headers=H("nope")).status_code == 401     # auth precedes validation
    assert dev.post("/api/ingest/samples", json=batch(), headers=OP).status_code == 401   # user key is not a device token
    r = dev.post("/api/ingest/samples", json=batch(), headers=H(TOK_W))
    assert r.status_code == 202 and r.json() == {"device_id": "ESP32-VECU-01", "kind": "wokwi", "accepted": 10, "buffered": 10}


def test_ingest_disabled_without_tokens(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "device_tokens", "")
    assert client.post("/api/ingest/samples", json=batch(), headers=H(TOK_W)).status_code == 401


def test_short_or_unknown_kind_tokens_are_ignored(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "device_tokens", "a:wokwi:short,b:badkind:0123456789abcdef0123,c:wokwi:0123456789abcdef0123")
    assert list(s.device_token_map.values()) == [("c", "wokwi")]


def test_ingest_validation(dev):
    bad = batch(); bad["samples"][0]["rpm"] = 99999
    assert dev.post("/api/ingest/samples", json=bad, headers=H(TOK_W)).status_code == 422
    assert dev.post("/api/ingest/samples", json=batch(dtc=["XYZ"]), headers=H(TOK_W)).status_code == 422
    assert dev.post("/api/ingest/samples", json=batch(device_id="../etc"), headers=H(TOK_W)).status_code == 422
    assert dev.post("/api/ingest/samples", json={"device_id": "a", "samples": []}, headers=H(TOK_W)).status_code == 422
    assert dev.post("/api/ingest/samples", json=batch(n=101), headers=H(TOK_W)).status_code == 422


def test_device_id_bound_to_credential(dev):
    assert dev.post("/api/ingest/samples", json=batch(), headers=H(TOK_W)).status_code == 202
    r = dev.post("/api/ingest/samples", json=batch(), headers=H(TOK_E))
    assert r.status_code == 409 and r.json()["error"]["code"] == "device_id_conflict"


def test_device_status_and_samples(dev):
    dev.post("/api/ingest/samples", json=batch(12, dtc=["P0300"], pending_dtc=["P0171"], mil=True, profile="petrol_1.6_i4"), headers=H(TOK_W))
    lst = dev.get("/api/devices/", headers=VIEW).json()
    assert len(lst) == 1 and lst[0]["online"] and lst[0]["kind"] == "wokwi" and lst[0]["dtc"] == ["P0300"] and lst[0]["samples_buffered"] == 12
    assert lst[0]["latest"]["rpm"] == 811
    s = dev.get("/api/devices/ESP32-VECU-01/samples", params={"limit": 5}, headers=VIEW).json()
    assert len(s["samples"]) == 5 and s["samples"][-1]["seq"] == 11
    assert dev.get("/api/devices/ghost", headers=VIEW).status_code == 404
    assert dev.get("/api/devices/").status_code == 401           # user auth still required for reading


def test_buffer_is_bounded(dev):
    for _ in range(7):
        dev.post("/api/ingest/samples", json=batch(100), headers=H(TOK_W))
    st = dev.get("/api/devices/ESP32-VECU-01", headers=VIEW).json()
    assert st["samples_buffered"] == devices.BUFFER_SIZE and st["total_received"] == 700


def test_direct_post_cannot_claim_device_provenance(dev):
    v = make_vehicle(dev, fuel="Petrol", brand="Toyota", model="Corolla")
    for src in ("wokwi", "obd_emulator", "real"):   # "real" does not exist in this simulation-only build
        r = dev.post("/api/diagnostics/", headers=OP, json={"vehicle_id": v["id"], "data_source": src, "samples": batch(5)["samples"]})
        assert r.status_code == 501, src


def test_from_device_runs_diagnostic_with_trusted_source(dev):
    v = make_vehicle(dev, fuel="Petrol", brand="Toyota", model="Corolla")
    dev.post("/api/ingest/samples", json=batch(20, dtc=["P0115"], ground_truth={"faults": ["P0115"]}), headers=H(TOK_W))
    r = dev.post("/api/diagnostics/from-device", headers=OP, json={"vehicle_id": v["id"], "device_id": "ESP32-VECU-01", "window": 15})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["data_source"] == "wokwi" and d["sample_count"] == 15 and d["dtc_codes"][0]["code"] == "P0115" and d["dtc_codes"][0]["known"]
    assert d["ai_result"]["mode"] == "DEMO" and d["ai_result"]["confidence"] is None
    assert any("Wokwi" in lim["en"] for lim in d["ai_result"]["limitations"])
    assert "ground_truth" not in json.dumps(d)                    # labels never reach the AI/report
    # persisted + reportable
    assert dev.get(f"/api/diagnostics/{d['id']}", headers=OP).json()["data_source"] == "wokwi"


def test_from_device_source_mapping_and_errors(dev):
    v = make_vehicle(dev, fuel="Petrol", brand="Toyota", model="Corolla")
    dev.post("/api/ingest/samples", json=batch(10, device_id="EMU"), headers=H(TOK_E))
    ok = lambda i: dev.post("/api/diagnostics/from-device", headers=OP, json={"vehicle_id": v["id"], "device_id": i}).json()  # noqa: E731
    assert ok("EMU")["data_source"] == "obd_emulator"
    body = {"vehicle_id": v["id"], "device_id": "nope"}
    assert dev.post("/api/diagnostics/from-device", headers=OP, json=body).status_code == 404
    dev.post("/api/ingest/samples", json=batch(3, device_id="FEW"), headers=H(TOK_W))
    assert dev.post("/api/diagnostics/from-device", headers=OP, json={**body, "device_id": "FEW"}).json()["error"]["code"] == "not_enough_samples"
    assert dev.post("/api/diagnostics/from-device", headers=VIEW, json={**body, "device_id": "EMU"}).status_code == 403   # viewers cannot write
    assert dev.post("/api/diagnostics/from-device", headers=OP, json={"vehicle_id": 99999, "device_id": "EMU"}).status_code == 404


def test_stale_data_rejected(dev, monkeypatch):
    v = make_vehicle(dev, fuel="Petrol", brand="Toyota", model="Corolla")
    dev.post("/api/ingest/samples", json=batch(10), headers=H(TOK_W))
    with devices._lock:
        devices._devices["ESP32-VECU-01"].last_wall -= 500
    r = dev.post("/api/diagnostics/from-device", headers=OP, json={"vehicle_id": v["id"], "device_id": "ESP32-VECU-01", "max_age_s": 60})
    assert r.status_code == 409 and r.json()["error"]["code"] == "device_data_stale"
    assert dev.get("/api/devices/ESP32-VECU-01", headers=VIEW).json()["online"] is False


def test_health_reports_sources(dev):
    ds = dev.get("/api/health").json()["data_sources"]
    assert ds["simulated"] and ds["wokwi"] and ds["obd_emulator"]


# ----------------------------------------------------------------- gateway parsing + end-to-end replay
def test_parse_ecu_line():
    ok = '{"v":1,"type":"sample","device_id":"X","seq":3,"uptime_ms":1500,"profile":"p","fuel_type":"Petrol","state":"idle","readings":{"rpm":800,"o2_b1s1_v":null,"coolant_temp_c":90.5},"extra":{"battery_v":14.1},"dtc":["P0300"],"pending_dtc":[],"mil":true,"ground_truth":{"faults":["P0300"]}}'
    r = gc.parse_ecu_line(ok)
    assert r["sample"]["rpm"] == 800 and "o2_b1s1_v" not in r["sample"] and r["sample"]["battery_v"] == 14.1 and r["dtc"] == ["P0300"]
    assert "received_at" in r["sample"]
    for bad in ("# text", "", "{broken", '{"v":2,"type":"sample","readings":{}}', '{"v":1,"type":"hello"}', "[1,2]", '{"v":1,"type":"sample","readings":5}'):
        assert gc.parse_ecu_line(bad) is None


def _gateway_into_backend(client, monkeypatch, lines, token):
    """Run the real gateway Sender, replacing only the HTTP transport with the in-process TestClient."""
    def post(self, b):
        r = client.post("/api/ingest/samples", json=b, headers={"X-Device-Token": self.token})
        if r.status_code != 202:
            raise RuntimeError(r.text)
    monkeypatch.setattr(gc.Sender, "_post", post)
    sender = None
    for ln in lines:
        rec = gc.parse_ecu_line(ln)
        if rec:
            sender = sender or gc.Sender("http://x", token, rec["device_id"], batch_size=10)
            sender.add(rec); sender.maybe_flush()
    sender.maybe_flush(force=True)
    return sender


@pytest.mark.skipif(not shutil.which("g++"), reason="g++ not available")
@pytest.mark.parametrize("script,expect_rule", [
    ("0:start;0:mode idle;18:fault P0300", "rough_idle"),
    ("0:start;0:mode idle;12:fault P0171", "lean_mixture"),
    ("0:start;0:mode cruise;5:fault P0217", "coolant_overtemp"),
])
def test_firmware_model_stream_end_to_end(dev, monkeypatch, tmp_path, script, expect_rule):
    fw = ROOT / "firmware" / "wokwi"
    exe = tmp_path / "sim"
    subprocess.run(["g++", "-std=c++11", "-I", str(fw / "include"), str(fw / "src/ecu_model.cpp"), str(fw / "tools/sim_native.cpp"), "-o", str(exe), "-lm"], check=True)
    secs = "170" if expect_rule == "coolant_overtemp" else "90"
    out = subprocess.run([str(exe), "--seconds", secs, "--script", script], capture_output=True, text=True, check=True).stdout.splitlines()
    sender = _gateway_into_backend(dev, monkeypatch, out, TOK_W)
    assert sender.sent == len(out) and sender.dropped == 0
    st = dev.get("/api/devices/ESP32-VECU-01", headers=VIEW).json()
    assert st["samples_buffered"] == devices.BUFFER_SIZE or st["samples_buffered"] == len(out)
    v = make_vehicle(dev, fuel="Petrol", brand="Toyota", model="Corolla")
    d = dev.post("/api/diagnostics/from-device", headers=OP, json={"vehicle_id": v["id"], "device_id": "ESP32-VECU-01", "window": 60}).json()
    ids = {f["id"] for f in d["ai_result"]["faults"]}
    assert expect_rule in ids, (ids, d["sensor_summary"])
    assert d["data_source"] == "wokwi"


@pytest.mark.skipif(not shutil.which("g++"), reason="g++ not available")
def test_firmware_normal_stream_has_no_false_alarm(dev, monkeypatch, tmp_path):
    fw = ROOT / "firmware" / "wokwi"
    exe = tmp_path / "sim"
    subprocess.run(["g++", "-std=c++11", "-I", str(fw / "include"), str(fw / "src/ecu_model.cpp"), str(fw / "tools/sim_native.cpp"), "-o", str(exe), "-lm"], check=True)
    out = subprocess.run([str(exe), "--seconds", "120", "--script", "0:start;0:mode idle;30:mode cruise"], capture_output=True, text=True, check=True).stdout.splitlines()
    _gateway_into_backend(dev, monkeypatch, out, TOK_W)
    v = make_vehicle(dev, fuel="Petrol", brand="Toyota", model="Corolla")
    d = dev.post("/api/diagnostics/from-device", headers=OP, json={"vehicle_id": v["id"], "device_id": "ESP32-VECU-01", "window": 60}).json()
    assert d["fault_count"] == 0 and d["severity"] in ("none", "info"), d["ai_result"]["faults"]


def test_sender_retries_and_bounds_queue(monkeypatch):
    calls = {"n": 0}
    def post(self, b):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise OSError("connection refused")
    monkeypatch.setattr(gc.Sender, "_post", post)
    s = gc.Sender("http://x", "t", "D", batch_size=1, max_queue=5)
    rec = {"sample": {"rpm": 1}, "dtc": []}
    for _ in range(8):
        s.add(rec)
    assert s.dropped == 3 and len(s.queue) == 5
    s.maybe_flush(force=True)
    assert s.connected is False and len(s.queue) == 5 and s.failures == 1      # backoff armed, nothing lost
    s.maybe_flush(force=True)
    assert len(s.queue) == 5                                                    # still within backoff window
    s._retry_at = 0
    s.maybe_flush(force=True); assert s.failures == 2; s._retry_at = 0
    s.maybe_flush(force=True)
    assert s.connected is True and not s.queue and s.sent == 5


def test_sender_drops_permanently_bad_batches(monkeypatch):
    import urllib.error, io
    def post(self, b):
        raise gc._Dropped()
    monkeypatch.setattr(gc.Sender, "_post", post)
    s = gc.Sender("http://x", "t", "D"); [s.add({"sample": {}, "dtc": []}) for _ in range(3)]
    s.maybe_flush(force=True)
    assert not s.queue and s.dropped == 3


# ----------------------------------------------------------------- ecu_gateway main(): replay file and a real TCP "serial" source
def _fake_stream(n=40):
    return [json.dumps({"v": 1, "type": "sample", "device_id": "ESP32-VECU-01", "seq": i, "uptime_ms": i * 500, "profile": "petrol_1.6_i4",
                        "fuel_type": "Petrol", "state": "idle", "readings": {"rpm": 800 + i, "coolant_temp_c": 90, "o2_b1s1_v": 0.5},
                        "extra": {"battery_v": 14.1}, "dtc": [], "pending_dtc": [], "mil": False, "ground_truth": {"faults": []}}) for i in range(n)]


def test_ecu_gateway_replay_file(dev, monkeypatch, tmp_path):
    import ecu_gateway
    def post(self, b):
        assert dev.post("/api/ingest/samples", json=b, headers=H(self.token)).status_code == 202
    monkeypatch.setattr(gc.Sender, "_post", post)
    f = tmp_path / "run.jsonl"
    f.write_text("# AutoDiag Pro Virtual ECU v1\n" + "\n".join(_fake_stream()) + "\n{garbage\n")
    assert ecu_gateway.main(["--source", f"replay:{f}", "--token", TOK_W]) == 0
    assert dev.get("/api/devices/ESP32-VECU-01", headers=VIEW).json()["total_received"] == 40


def test_ecu_gateway_tcp_serial_source(dev, monkeypatch):
    pytest.importorskip("serial")
    import socketserver, threading, ecu_gateway
    lines = ("# boot\n" + "\n".join(_fake_stream(25)) + "\n").encode()

    class H1(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.sendall(lines)
            import time; time.sleep(0.5)       # then close => the gateway sees EOF/exception and would reconnect; we stop it below
    srv = socketserver.TCPServer(("127.0.0.1", 0), H1); threading.Thread(target=srv.serve_forever, daemon=True).start()
    stop = []

    def post(self, b):
        assert dev.post("/api/ingest/samples", json=b, headers=H(self.token)).status_code == 202
        if self.sent + len(b["samples"]) >= 25 and not stop:
            stop.append(1)
            raise KeyboardInterrupt            # simulate Ctrl+C once everything has arrived
    monkeypatch.setattr(gc.Sender, "_post", post)
    try:
        ecu_gateway.main(["--source", f"socket://127.0.0.1:{srv.server_address[1]}", "--token", TOK_W, "--batch-size", "5"])
    finally:
        srv.shutdown(); srv.server_close()
    assert dev.get("/api/devices/ESP32-VECU-01", headers=VIEW).json()["total_received"] >= 25
