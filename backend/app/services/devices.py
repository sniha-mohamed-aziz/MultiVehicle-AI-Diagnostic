"""In-memory ingestion buffer for device streams.

Deliberately NOT persisted: it holds the most recent samples per device so the UI can show a live view and the user can
run a diagnostic on a recent window. Diagnostics (with their samples) are persisted by run_diagnostic as usual.
"""
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.core.errors import AppError
from app.schemas.device import DeviceStatus, IngestBatch, IngestSample

BUFFER_SIZE = 600
ONLINE_WINDOW_S = 10.0


@dataclass
class _Device:
    kind: str
    token_name: str
    samples: deque = field(default_factory=lambda: deque(maxlen=BUFFER_SIZE))   # (monotonic_ts, IngestSample)
    total: int = 0
    dtc: list[str] = field(default_factory=list)
    pending: list[str] = field(default_factory=list)
    mil: bool | None = None
    fuel_type: str | None = None
    profile: str | None = None
    state: str | None = None
    ground_truth: dict | None = None
    last_wall: float | None = None


_lock = threading.Lock()
_devices: dict[str, _Device] = {}


def reset() -> None:
    with _lock:
        _devices.clear()


def authenticate(token: str | None) -> tuple[str, str]:
    """Return (token_name, kind). Constant-time comparison against every configured token."""
    found: tuple[str, str] | None = None
    if token:
        for t, ident in get_settings().device_token_map.items():
            if secrets.compare_digest(t.encode(), token.encode()):
                found = ident
    if not found:
        raise AppError(401, "invalid_device_token", "Missing or invalid device token (X-Device-Token).")
    return found


def ingest(token_name: str, kind: str, batch: IngestBatch) -> tuple[int, int]:
    now = time.monotonic()
    with _lock:
        dev = _devices.get(batch.device_id)
        if dev is None:
            dev = _devices[batch.device_id] = _Device(kind=kind, token_name=token_name)
        elif dev.kind != kind or dev.token_name != token_name:
            # A device id is bound to the credential that first used it: another token cannot overwrite its stream.
            raise AppError(409, "device_id_conflict", f"Device id '{batch.device_id}' is already used by another credential.")
        for s in batch.samples:
            dev.samples.append((now, s))
        dev.total += len(batch.samples)
        dev.dtc, dev.pending = list(batch.dtc), list(batch.pending_dtc)
        for attr in ("mil", "fuel_type", "profile", "state", "ground_truth"):
            v = getattr(batch, attr)
            if v is not None:
                setattr(dev, attr, v)
        dev.last_wall = time.time()
        return len(batch.samples), len(dev.samples)


def _status(device_id: str, d: _Device) -> DeviceStatus:
    from datetime import datetime, timezone

    age = (time.time() - d.last_wall) if d.last_wall else None
    return DeviceStatus(
        device_id=device_id, kind=d.kind, online=age is not None and age <= ONLINE_WINDOW_S,  # type: ignore[arg-type]
        last_seen=datetime.fromtimestamp(d.last_wall, tz=timezone.utc) if d.last_wall else None,
        seconds_since_last=round(age, 1) if age is not None else None, samples_buffered=len(d.samples), total_received=d.total,
        dtc=d.dtc, pending_dtc=d.pending, mil=d.mil, fuel_type=d.fuel_type, profile=d.profile, state=d.state,
        latest=d.samples[-1][1] if d.samples else None)


def list_devices() -> list[DeviceStatus]:
    with _lock:
        return [_status(k, v) for k, v in sorted(_devices.items())]


def get_device(device_id: str) -> _Device:
    d = _devices.get(device_id)
    if d is None:
        raise AppError(404, "device_not_found", f"No data received from device '{device_id}'.")
    return d


def device_status(device_id: str) -> DeviceStatus:
    with _lock:
        return _status(device_id, get_device(device_id))


def recent(device_id: str, window: int, max_age_s: float | None = None) -> tuple[_Device, list[IngestSample]]:
    with _lock:
        d = get_device(device_id)
        if max_age_s is not None and (d.last_wall is None or time.time() - d.last_wall > max_age_s):
            raise AppError(409, "device_data_stale", f"The latest data from '{device_id}' is older than {max_age_s:.0f} s. Is the gateway running?")
        items = [s for _, s in list(d.samples)[-window:]]
    return d, items
