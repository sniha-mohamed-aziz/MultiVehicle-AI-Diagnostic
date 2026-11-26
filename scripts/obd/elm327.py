"""ELM327 client (pyserial, `socket://` URLs). In this project its only peer is the software emulator (scripts/obd/emulator.py).
It implements the generic ELM327/OBD-II request flow, but it has never been run against a physical adapter or vehicle: no such use is supported or claimed."""
import re
import time

from . import codec


class ObdError(Exception):
    pass


class NoData(ObdError):
    pass


_NOISE = ("SEARCHING...", "BUS INIT:", "OK")


class Elm327:
    def __init__(self, port: str, baud: int = 38400, timeout: float = 3.0, sleep: float = 0.0):
        try:
            import serial  # type: ignore
        except ImportError as e:
            raise ObdError("pyserial is required: pip install -r scripts/requirements-gateway.txt") from e
        self._serial_mod = serial
        try:
            self.ser = serial.serial_for_url(port, baudrate=baud, timeout=0.2)
        except (serial.SerialException, OSError) as e:
            raise ObdError(f"cannot open {port}: {e}") from e
        self.timeout, self.id, self.protocol = timeout, "", ""
        self.supported: set[int] = set()
        self._sleep = sleep

    def close(self):
        try:
            self.ser.close()
        except Exception:
            pass

    # ------------------------------------------------------------------ transport
    def _command(self, cmd: str, timeout: float | None = None) -> list[str]:
        """Send one command, return the cleaned reply lines (echo and prompt removed)."""
        ser_err = self._serial_mod.SerialException
        try:
            self.ser.reset_input_buffer()
            self.ser.write((cmd + "\r").encode())
            deadline = time.monotonic() + (timeout or self.timeout)
            buf = b""
            while time.monotonic() < deadline:
                chunk = self.ser.read(self.ser.in_waiting or 1)     # returns as soon as a byte arrives (read(n) would wait for n bytes)
                if chunk:
                    buf += chunk
                    if b">" in buf:
                        break
            else:
                raise ObdError(f"timeout waiting for reply to {cmd!r} (adapter not responding?)")
        except (ser_err, OSError) as e:
            raise ObdError(f"connection to the adapter lost ({e})") from e
        text = buf.decode(errors="replace").split(">")[0]
        lines = [ln.strip() for ln in re.split(r"[\r\n]+", text) if ln.strip()]
        if lines and lines[0].replace(" ", "").upper() == cmd.replace(" ", "").upper():
            lines = lines[1:]                     # echo
        return lines

    def _at(self, cmd: str) -> str:
        return " ".join(self._command(cmd))

    # ------------------------------------------------------------------ session
    def connect(self) -> None:
        r = self._command("ATZ", timeout=self.timeout + 2.0)
        self.id = next((x for x in r if "ELM" in x.upper()), "")
        if not self.id:
            raise ObdError(f"not an ELM327 adapter (ATZ answered {r!r})")
        for c in ("ATE0", "ATL0", "ATS0", "ATH0", "ATSP0"):
            if "OK" not in self._at(c):
                raise ObdError(f"adapter rejected {c}")
        self.protocol = self._at("ATDP")
        self.supported = self._discover()
        if not self.supported:
            raise ObdError("adapter reachable but the vehicle (ECU) did not answer: ignition off, or no OBD-II connection (UNABLE TO CONNECT)")

    @property
    def is_emulator(self) -> bool:
        return "EMULATOR" in self.id.upper()

    def _discover(self) -> set[int]:
        found: set[int] = set()
        base = 0x00
        while base <= 0x40:
            try:
                data = self.query(0x01, base)
            except NoData:
                break
            found |= codec.parse_supported(base, data[:4])
            if (base + 0x20) not in found:
                break
            base += 0x20
        return {p for p in found if p % 0x20 != 0}

    # ------------------------------------------------------------------ queries
    @staticmethod
    def _hex_bytes(lines: list[str]) -> bytes:
        """Join reply lines (single or multi-frame '<len>' / '0: ..' format) into raw bytes."""
        out = b""
        for ln in lines:
            ln = re.sub(r"^[0-9A-F]:\s*", "", ln.strip().upper()) if re.match(r"^[0-9A-F]:", ln.strip().upper()) else ln.strip().upper()
            if re.fullmatch(r"[0-9A-F]{3}", ln):          # multi-frame length line
                continue
            h = ln.replace(" ", "")
            if re.fullmatch(r"([0-9A-F]{2})+", h):
                out += bytes.fromhex(h)
        return out

    def _request(self, cmd: str) -> bytes:
        lines = [ln for ln in self._command(cmd) if ln.upper() not in _NOISE and not ln.upper().startswith(("SEARCHING", "BUS INIT"))]
        if not lines:
            raise NoData(cmd)
        up = " ".join(lines).upper()
        if "NO DATA" in up:
            raise NoData(cmd)
        for bad in ("UNABLE TO CONNECT", "CAN ERROR", "BUS ERROR", "BUS BUSY", "BUFFER FULL", "STOPPED", "DATA ERROR", "?"):
            if bad in up:
                raise ObdError(f"{cmd}: {bad}")
        return self._hex_bytes(lines)

    def query(self, mode: int, pid: int) -> bytes:
        """Data bytes of a mode-01 style answer (after the '41 PID' header)."""
        raw = self._request(f"{mode:02X}{pid:02X}")
        hdr = bytes([mode + 0x40, pid])
        i = raw.find(hdr)
        if i < 0:
            raise ObdError(f"unexpected answer to {mode:02X}{pid:02X}: {raw.hex()}")
        return raw[i + 2:]

    def read_pid(self, pid: int) -> float | None:
        key, n, dec, _ = codec.PIDS[pid]
        try:
            data = self.query(0x01, pid)
        except NoData:
            return None
        if len(data) < n:
            raise ObdError(f"short answer for PID {pid:02X}: {data.hex()}")
        return dec(data)

    def read_sample(self) -> dict:
        """One snapshot of every supported polled PID, keyed like the backend's SensorSample (+ extras)."""
        s: dict = {}
        for pid in codec.POLL_ORDER:
            if pid not in self.supported:
                continue
            if pid == codec.PID_FUEL_STATUS:
                try:
                    s["fuel_system_status"] = self.query(0x01, 0x03)[0]
                except NoData:
                    pass
                continue
            if pid == 0x23 and 0x0A in self.supported:
                continue
            v = self.read_pid(pid)
            if v is not None:
                s[codec.PIDS[pid][0]] = round(v, 3)
        if self._sleep:
            time.sleep(self._sleep)
        return s

    def monitor_status(self) -> tuple[bool, int]:
        d = self.query(0x01, 0x01)
        return bool(d[0] & 0x80), d[0] & 0x7F

    def _dtcs(self, mode: int) -> list[str]:
        raw = self._request(f"{mode:02X}")
        if not raw or raw[0] != mode + 0x40:
            raise ObdError(f"unexpected DTC answer: {raw.hex()}")
        rest = raw[1:]
        if len(rest) % 2 == 1:                 # CAN framing: first byte is the DTC count
            rest = rest[1:]
        codes = [codec.decode_dtc(rest[i:i + 2]) for i in range(0, len(rest) - 1, 2) if rest[i:i + 2] != b"\x00\x00"]
        return list(dict.fromkeys(codes))

    def stored_dtcs(self) -> list[str]:
        return self._dtcs(0x03)

    def pending_dtcs(self) -> list[str]:
        return self._dtcs(0x07)

    def clear_dtcs(self) -> None:
        """Mode 04: erases stored DTCs AND freeze-frame/readiness data on a real vehicle. Only call on explicit user request."""
        raw = self._request("04")
        if 0x44 not in raw:
            raise ObdError(f"adapter/vehicle did not confirm clear: {raw.hex()}")

    def voltage(self) -> str:
        return self._at("ATRV")
