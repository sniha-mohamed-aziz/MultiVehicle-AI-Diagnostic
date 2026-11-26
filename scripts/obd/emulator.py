"""Software ELM327 emulator (TCP). SIMULATION ONLY: answers like an ELM327 adapter attached to the VehicleSim model.

Supported: AT commands (Z, E0/1, L0/1, S0/1, H0/1, SP*, DP, DPN, RV, I, @1, AT/ST/M0/CAF/SH...), OBD modes 01 (live PIDs incl. support
bitmaps), 03 (stored DTCs), 04 (clear), 07 (pending), 09 02 (VIN). CAN-style framing (count byte after 43/47, multi-line "0:/1:" frames for
long answers). Use from the client with  socket://127.0.0.1:35000 ."""
import socketserver
import threading
import time

from . import codec
from .vehicle_sim import VehicleSim

ELM_ID = "ELM327 v1.5 (AutoDiag EMULATOR)"
PROMPT = "\r\r>"
VIN = "AUTODIAGEMU000001"


class Elm327State:
    def __init__(self, sim: VehicleSim, warmup_searching: bool = True, realtime: bool = True):
        self.sim, self.realtime = sim, realtime
        self.lock = threading.Lock()
        self.last = time.monotonic()
        self.echo = self.linefeed = True
        self.spaces = True
        self.headers = False
        self.searched = not warmup_searching
        self.supported = {pid for pid in codec.PIDS if not (sim.diesel and pid in (0x14, 0x15, 0x0A)) and not (not sim.diesel and pid == 0x23)}
        self.supported |= {codec.PID_FUEL_STATUS, codec.PID_MONITOR_STATUS}
        self.supported |= {0x20, 0x40}          # chain bits so clients discover all ranges
        self.commands = 0

    def _fmt(self, data: bytes) -> str:
        sep = " " if self.spaces else ""
        return sep.join(f"{b:02X}" for b in data)

    def _frames(self, payload: bytes) -> str:
        """CAN single frame up to 7 data bytes; longer answers use the ELM '<len>\\r0: ...\\r1: ...' format."""
        if len(payload) <= 7:
            return self._fmt(payload)
        lines = [f"{len(payload):03X}", f"0: {self._fmt(payload[:6])}"]
        rest, i = payload[6:], 1
        while rest:
            lines.append(f"{i % 16:X}: {self._fmt(rest[:7])}")
            rest, i = rest[7:], i + 1
        return "\r".join(lines)

    def _tick(self):
        now = time.monotonic()
        if self.realtime:
            self.sim.advance(min(5.0, now - self.last))
        self.last = now

    # ---------------------------------------------------------------- command handling
    def handle(self, raw: str) -> str:
        """Return the reply text for one command line (without echo/prompt)."""
        cmd = raw.replace(" ", "").upper()
        self.commands += 1
        if not cmd:
            return ""
        with self.lock:
            self._tick()
            if cmd.startswith("AT"):
                return self._at(cmd[2:])
            return self._obd(cmd)

    def _at(self, c: str) -> str:
        if c == "Z" or c == "WS":
            self.echo = self.linefeed = self.spaces = True; self.headers = False; self.searched = False
            return "\r\r" + ELM_ID
        if c == "I":
            return ELM_ID
        if c == "@1":
            return "AUTODIAG ELM327 EMULATOR"
        if c in ("E0", "E1"): self.echo = c == "E1"; return "OK"
        if c in ("L0", "L1"): self.linefeed = c == "L1"; return "OK"
        if c in ("S0", "S1"): self.spaces = c == "S1"; return "OK"
        if c in ("H0", "H1"): self.headers = c == "H1"; return "OK"
        if c == "DP": return "AUTO, ISO 15765-4 (CAN 11/500)"
        if c == "DPN": return "A6"
        if c == "RV": return f"{self.sim.sample()['battery_v']:.1f}V"
        if c.startswith(("SP", "TP", "AT", "ST", "M", "CAF", "SH", "CFC", "AL", "D0", "D1", "PC", "CRA", "FE", "BI", "R0", "R1")):
            return "OK"
        return "?"

    def _obd(self, c: str) -> str:
        try:
            raw = bytes.fromhex(c)
        except ValueError:
            return "?"
        if not raw:
            return "?"
        mode = raw[0]
        if not self.searched and mode == 0x01:
            self.searched = True
            return "SEARCHING...\r" + self._obd(c)
        if mode == 0x01 and len(raw) == 2:
            return self._mode01(raw[1])
        if mode in (0x03, 0x07) and len(raw) == 1:
            codes = self.sim.stored if mode == 0x03 else []
            payload = bytes([mode + 0x40, len(codes)]) + b"".join(codec.encode_dtc(x) for x in codes)
            return self._frames(payload)
        if mode == 0x04 and len(raw) == 1:
            self.sim.clear_dtc()
            return self._fmt(bytes([0x44]))
        if mode == 0x09 and len(raw) == 2:
            if raw[1] == 0x00: return self._fmt(bytes([0x49, 0x00, 0x40, 0x00, 0x00, 0x00]))
            if raw[1] == 0x02: return self._frames(bytes([0x49, 0x02, 0x01]) + VIN.encode())
        return "NO DATA"

    def _mode01(self, pid: int) -> str:
        if pid in (0x00, 0x20, 0x40, 0x60):
            if pid != 0x00 and (pid - 0x20) not in {0x00, 0x20, 0x40, 0x60} and False:
                return "NO DATA"
            if pid == 0x60: return "NO DATA"
            return self._fmt(bytes([0x41, pid]) + codec.supported_mask(self.supported, pid))
        if pid not in self.supported:
            return "NO DATA"
        s = self.sim.sample()
        if pid == codec.PID_MONITOR_STATUS:
            a = (0x80 if self.sim.mil() else 0) | min(127, len(self.sim.stored))
            return self._fmt(bytes([0x41, 0x01, a, 0x07, 0xE5, 0x00]))
        if pid == codec.PID_FUEL_STATUS:
            return self._fmt(bytes([0x41, 0x03, int(s["fuel_system_status"]), 0x00]))
        key, _, _, enc = codec.PIDS[pid]
        if key not in s:
            return "NO DATA"
        return self._fmt(bytes([0x41, pid]) + enc(s[key]))


class _Handler(socketserver.StreamRequestHandler):
    def handle(self):
        st: Elm327State = self.server.state  # type: ignore[attr-defined]
        buf = b""
        while True:
            try:
                chunk = self.request.recv(256)
            except OSError:
                return
            if not chunk:
                return
            buf += chunk
            while b"\r" in buf or b"\n" in buf:
                idx = min(i for i in (buf.find(b"\r"), buf.find(b"\n")) if i >= 0)
                line, buf = buf[:idx].decode(errors="replace"), buf[idx + 1:]
                if not line.strip():
                    continue
                out = (line.strip() + "\r" if st.echo else "") + st.handle(line)
                try:
                    self.request.sendall((out + PROMPT).encode())
                except OSError:
                    return


class EmulatorServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, addr, state: Elm327State):
        super().__init__(addr, _Handler)
        self.state = state

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.serve_forever, daemon=True)
        t.start()
        return t
