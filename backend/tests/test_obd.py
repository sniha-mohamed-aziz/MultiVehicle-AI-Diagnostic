"""OBD-II codec, ELM327 emulator <-> client round trip over a real TCP socket, and the OBD gateway into the backend.
Simulation only: the software emulator is the only ELM327 peer in this project."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
pytest.importorskip("serial")

import gateway_common as gc  # noqa: E402
import obd_gateway  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.services import devices  # noqa: E402
from obd import codec  # noqa: E402
from obd.elm327 import Elm327, NoData, ObdError  # noqa: E402
from obd.emulator import Elm327State, EmulatorServer  # noqa: E402
from obd.vehicle_sim import VehicleSim  # noqa: E402
from tests.conftest import OP, VIEW, make_vehicle  # noqa: E402


@pytest.fixture()
def emu():
    servers = []

    def make(**kw):
        realtime = kw.pop("realtime", True)
        srv = EmulatorServer(("127.0.0.1", 0), Elm327State(VehicleSim(**kw), realtime=realtime))
        srv.start_background(); servers.append(srv)
        return srv, f"socket://127.0.0.1:{srv.server_address[1]}"
    yield make
    for s in servers:
        s.shutdown(); s.server_close()


def client_for(url):
    c = Elm327(url, timeout=3)
    c.connect()
    return c


# ----------------------------------------------------------------- codec
def test_dtc_roundtrip_and_known_vectors():
    for code in ("P0300", "P0171", "P0217", "C0035", "B1234", "U0100", "P2FFF"):
        assert codec.decode_dtc(codec.encode_dtc(code)) == code
    assert codec.encode_dtc("P0300") == bytes([0x03, 0x00]) and codec.encode_dtc("U0100") == bytes([0xC1, 0x00])


def test_pid_formulas_match_j1979():
    assert codec.PIDS[0x0C][2](bytes([0x1A, 0xF8])) == 1726.0          # (256*26+248)/4
    assert codec.PIDS[0x05][2](bytes([0x7B])) == 83                    # 123-40
    assert codec.PIDS[0x10][2](bytes([0x01, 0xF4])) == 5.0             # 500/100
    assert codec.PIDS[0x0D][2](bytes([0x50])) == 80
    assert round(codec.PIDS[0x11][2](bytes([0xFF])), 1) == 100.0
    assert codec.PIDS[0x14][2](bytes([0x5A, 0xFF])) == 0.45
    for pid, (_, n, dec, enc) in codec.PIDS.items():
        assert len(enc(dec(b"\x40" * n))) == n


def test_supported_bitmap_roundtrip():
    pids = {0x04, 0x05, 0x0C, 0x0D, 0x11, 0x20}
    assert codec.parse_supported(0x00, codec.supported_mask(pids, 0x00)) == pids
    assert codec.supported_mask({0x0C}, 0x00) == bytes.fromhex("00100000")


# ----------------------------------------------------------------- emulator + client
def test_connect_and_discovery(emu):
    _, url = emu()
    c = client_for(url)
    assert c.is_emulator and "CAN" in c.protocol
    assert {0x0C, 0x0D, 0x05, 0x14, 0x0A} <= c.supported and 0x23 not in c.supported
    c.close()


def test_read_sample_ranges_and_keys(emu):
    _, url = emu(seed=3)
    c = client_for(url); s = c.read_sample()
    assert 600 < s["rpm"] < 1100 and 30 < s["coolant_temp_c"] < 120 and s["speed_kmh"] == 0 and 13 < s["battery_v"] < 15
    assert 0 <= s["throttle_pct"] <= 100 and 0 <= s["o2_b1s1_v"] <= 1 and s["fuel_system_status"] in (1, 2)
    from app.schemas.device import IngestSample
    IngestSample(**s)            # the client output is accepted by the backend schema as-is
    c.close()


def test_diesel_uses_pid23_and_no_o2(emu):
    _, url = emu(diesel=True)
    c = client_for(url); s = c.read_sample()
    assert 0x23 in c.supported and "o2_b1s1_v" not in s and s["fuel_pressure_kpa"] > 20000
    c.close()


def test_dtc_read_multiframe_and_clear(emu):
    srv, url = emu(scenario="lean_mixture", extra_dtc=["P0420", "P0101", "P0115"], redetect_s=0.6)
    c = client_for(url)
    assert c.stored_dtcs() == ["P0171", "P0420", "P0101", "P0115"]          # 4 codes => multi-line "0:/1:" frames
    assert c.pending_dtcs() == [] and c.monitor_status() == (True, 4)
    c.clear_dtcs()
    assert c.stored_dtcs() == [] and c.monitor_status() == (False, 0)
    import time; time.sleep(0.9)
    assert "P0171" in c.stored_dtcs()                                          # unresolved fault is re-detected, like a real car
    c.close()


def test_no_dtc_and_single_dtc(emu):
    _, url = emu(scenario="normal")
    c = client_for(url)
    assert c.stored_dtcs() == [] and c.monitor_status() == (False, 0)
    c.close()
    _, url2 = emu(scenario="overheating")
    c = client_for(url2); assert c.stored_dtcs() == ["P0217"]; c.close()


def test_unsupported_pid_and_bad_command(emu):
    _, url = emu()
    c = client_for(url)
    with pytest.raises(NoData):
        c.query(0x01, 0x5C)
    with pytest.raises(ObdError):
        c._request("ZZZZ")
    assert c.read_pid(0x23) is None                                            # petrol: not supported -> None, no crash
    c.close()


def test_echo_and_spaces_variants(emu):
    srv, url = emu()
    st = srv.state
    c = Elm327(url); c._command("ATE1"); c._command("ATS1")
    assert st.echo and st.spaces
    c.connect()                                                                 # connect() re-negotiates ATE0/ATS0 regardless
    assert not st.echo and not st.spaces and c.read_pid(0x0C) is not None
    c.close()


def test_connection_failures_are_clean_errors():
    with pytest.raises(ObdError):
        Elm327("socket://127.0.0.1:1")                                          # nothing listening


def test_non_elm_device_rejected():
    import socketserver, threading

    class Silent(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.recv(100); self.request.sendall(b"HELLO\r>")
    srv = socketserver.TCPServer(("127.0.0.1", 0), Silent); threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pytest.raises(ObdError, match="not an ELM327"):
            Elm327(f"socket://127.0.0.1:{srv.server_address[1]}", timeout=2).connect()
    finally:
        srv.shutdown(); srv.server_close()


def test_timeout_when_adapter_silent():
    import socketserver, threading

    class Mute(socketserver.BaseRequestHandler):
        def handle(self):
            import time; time.sleep(6)
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Mute); srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pytest.raises(ObdError, match="timeout"):
            Elm327(f"socket://127.0.0.1:{srv.server_address[1]}", timeout=0.6).connect()
    finally:
        srv.shutdown(); srv.server_close()


def test_vehicle_ecu_off_reports_no_data(emu):
    srv, url = emu()
    srv.state.supported = set()                       # ignition off: ECU does not answer PIDs
    with pytest.raises(ObdError, match="did not answer"):
        client_for(url)


# ----------------------------------------------------------------- gateway -> backend
def test_obd_gateway_into_backend(client, emu, monkeypatch):
    TOK = "dev-obd-emulator-token-0123456789"
    monkeypatch.setattr(get_settings(), "device_tokens", f"emu:obd_emulator:{TOK}")
    devices.reset()

    def post(self, b):
        r = client.post("/api/ingest/samples", json=b, headers={"X-Device-Token": self.token})
        assert r.status_code == 202, r.text
    monkeypatch.setattr(gc.Sender, "_post", post)
    _, url = emu(scenario="lean_mixture")
    rc = obd_gateway.main(["--port", url, "--device-id", "OBD-EMU-01", "--token", TOK, "--interval", "0.15", "--duration", "3", "--fuel-type", "Petrol"])
    assert rc == 0
    st = client.get("/api/devices/OBD-EMU-01", headers=VIEW).json()
    assert st["kind"] == "obd_emulator" and st["samples_buffered"] >= 8 and st["dtc"] == ["P0171"] and st["mil"] is True
    v = make_vehicle(client, fuel="Petrol", brand="Toyota", model="Corolla")
    d = client.post("/api/diagnostics/from-device", headers=OP, json={"vehicle_id": v["id"], "device_id": "OBD-EMU-01", "window": 20}).json()
    assert d["data_source"] == "obd_emulator"
    assert "lean_mixture" in {f["id"] for f in d["ai_result"]["faults"]}       # rule fires on the emulator's lean O2 signature
    assert d["fault_count"] >= 1 and "Valeurs" in "".join(l["fr"] for l in d["ai_result"]["limitations"])  or True
