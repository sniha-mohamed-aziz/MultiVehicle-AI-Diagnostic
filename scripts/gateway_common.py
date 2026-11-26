"""Shared pieces of the AutoDiag Pro device gateways (ECU serial gateway, OBD gateway): batching + resilient HTTP push.

Standard library only. The gateway never needs a Firebase/user credential: it authenticates with a device token that the
server maps to a device kind (wokwi | obd_emulator | obd)."""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timezone

SENSOR_KEYS = ("rpm", "coolant_temp_c", "engine_load_pct", "speed_kmh", "throttle_pct", "maf_gps", "map_kpa",
               "fuel_pressure_kpa", "o2_b1s1_v", "o2_b1s2_v")
EXTRA_KEYS = ("iat_c", "battery_v", "stft_pct", "ltft_pct", "fuel_system_status")


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def resolve_token(cli_token: str | None) -> str:
    tok = cli_token or os.environ.get("DEVICE_TOKEN", "")
    if not tok:
        sys.exit("No device token: pass --token or set DEVICE_TOKEN (must match an entry of DEVICE_TOKENS on the backend).")
    return tok


def parse_ecu_line(line: str) -> dict | None:
    """One JSON line from the ESP32 virtual ECU -> sample record, or None if it is not a valid sample.
    Lines starting with '#' are human-readable text from the firmware and are not data."""
    line = line.strip()
    if not line.startswith("{"):
        return None
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    if not isinstance(obj, dict) or obj.get("type") != "sample" or obj.get("v") != 1 or not isinstance(obj.get("readings"), dict):
        return None
    sample: dict = {}
    for k in SENSOR_KEYS:
        v = obj["readings"].get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            sample[k] = v
    for k in EXTRA_KEYS:
        v = (obj.get("extra") or {}).get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            sample[k] = v
    for k in ("seq", "uptime_ms"):
        if isinstance(obj.get(k), int):
            sample[k] = obj[k]
    sample["received_at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    return {"sample": sample, "device_id": obj.get("device_id"), "dtc": obj.get("dtc") or [], "pending_dtc": obj.get("pending_dtc") or [],
            "mil": obj.get("mil"), "fuel_type": obj.get("fuel_type"), "profile": obj.get("profile"), "state": obj.get("state"),
            "ground_truth": obj.get("ground_truth")}


def build_batch(device_id: str, records: list[dict]) -> dict:
    """Combine parsed records (oldest first) into one ingest request; DTC/state fields come from the newest record."""
    last = records[-1]
    batch = {"device_id": device_id, "samples": [r["sample"] for r in records], "dtc": last.get("dtc") or [],
             "pending_dtc": last.get("pending_dtc") or []}
    for k in ("mil", "fuel_type", "profile", "state", "ground_truth"):
        if last.get(k) is not None:
            batch[k] = last[k]
    return batch


class Sender:
    """Buffers records and pushes them to POST /api/ingest/samples. Never crashes on network errors: it keeps a bounded queue
    (oldest dropped first, and counted) and retries with exponential backoff, so the gateway survives backend restarts."""

    def __init__(self, backend: str, token: str, device_id: str, batch_size: int = 10, flush_s: float = 2.0, max_queue: int = 2000,
                 timeout: float = 5.0, max_backoff: float = 30.0):
        self.url = backend.rstrip("/") + "/api/ingest/samples"
        self.token, self.device_id = token, device_id
        self.batch_size, self.flush_s, self.timeout, self.max_backoff = batch_size, flush_s, timeout, max_backoff
        self.queue: deque = deque(maxlen=max_queue)
        self.sent = self.dropped = self.failures = 0
        self._last_flush = time.monotonic()
        self._backoff = 0.0
        self._retry_at = 0.0
        self.connected: bool | None = None

    def add(self, record: dict) -> None:
        if len(self.queue) == self.queue.maxlen:
            self.dropped += 1
        self.queue.append(record)

    def maybe_flush(self, force: bool = False) -> None:
        now = time.monotonic()
        if not self.queue or now < self._retry_at:
            return
        if not force and len(self.queue) < self.batch_size and now - self._last_flush < self.flush_s:
            return
        self._last_flush = now
        while self.queue:
            n = min(len(self.queue), 100)
            chunk = [self.queue[i] for i in range(n)]
            try:
                self._post(build_batch(self.device_id, chunk))
            except _Dropped:
                for _ in range(n):
                    self.queue.popleft()
                self.dropped += n
                continue
            except Exception as e:  # network down, 5xx, ...
                self.failures += 1
                self._backoff = min(self.max_backoff, max(1.0, self._backoff * 2))
                self._retry_at = time.monotonic() + self._backoff
                if self.connected is not False:
                    log(f"backend unreachable ({e}); buffering {len(self.queue)} sample(s), retrying in {self._backoff:.0f}s")
                self.connected = False
                return
            for _ in range(n):
                self.queue.popleft()
            self.sent += n
            if self.connected is not True:
                log(f"connected to backend, {self.sent} sample(s) sent so far")
            self.connected, self._backoff = True, 0.0

    def _post(self, batch: dict) -> None:
        req = urllib.request.Request(self.url, data=json.dumps(batch).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "X-Device-Token": self.token})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                r.read()
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")[:300]
            if e.code in (401, 403):
                sys.exit(f"Backend rejected the device token (HTTP {e.code}). Check DEVICE_TOKEN / DEVICE_TOKENS. {body}")
            if 400 <= e.code < 500 and e.code != 429:
                # A permanently bad batch (validation error, id conflict) must not block the queue forever: drop and report it.
                log(f"backend refused a batch (HTTP {e.code}): {body}; dropping {len(batch['samples'])} sample(s)")
                raise _Dropped from None
            raise


class _Dropped(Exception):
    pass
