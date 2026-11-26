"""Device ingestion schemas (Wokwi virtual ECU, software ELM327 emulator: simulation only)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.ai.dtc import is_valid_format
from app.schemas.ai import SensorSample

DeviceKind = Literal["wokwi", "obd_emulator"]


class IngestSample(SensorSample):
    """SensorSample + transport metadata and the extra PIDs the devices report (not analysed by the DEMO rules yet)."""

    seq: int | None = Field(default=None, ge=0)
    uptime_ms: int | None = Field(default=None, ge=0)
    iat_c: float | None = Field(default=None, ge=-60, le=200)
    battery_v: float | None = Field(default=None, ge=0, le=40)
    stft_pct: float | None = Field(default=None, ge=-100, le=100)
    ltft_pct: float | None = Field(default=None, ge=-100, le=100)
    fuel_system_status: int | None = Field(default=None, ge=0, le=16)


def _codes(v: list[str]) -> list[str]:
    out: list[str] = []
    for c in v:
        c = c.strip().upper()
        if not is_valid_format(c):
            raise ValueError(f"'{c}' is not a valid DTC format (e.g. P0217)")
        if c not in out:
            out.append(c)
    return out


class IngestBatch(BaseModel):
    device_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    samples: list[IngestSample] = Field(min_length=1, max_length=100)
    dtc: list[str] = Field(default_factory=list, max_length=20)          # stored (confirmed) codes
    pending_dtc: list[str] = Field(default_factory=list, max_length=20)
    mil: bool | None = None
    fuel_type: str | None = Field(default=None, max_length=20)
    profile: str | None = Field(default=None, max_length=60)
    state: str | None = Field(default=None, max_length=20)
    # Simulator ground truth (Wokwi/emulator only). Stored for dataset labelling; NEVER fed to the AI provider.
    ground_truth: dict | None = None
    _v_dtc = field_validator("dtc", "pending_dtc")(_codes)


class IngestAck(BaseModel):
    device_id: str
    kind: DeviceKind
    accepted: int
    buffered: int


class DeviceStatus(BaseModel):
    device_id: str
    kind: DeviceKind
    online: bool
    last_seen: datetime | None
    seconds_since_last: float | None
    samples_buffered: int
    total_received: int
    dtc: list[str]
    pending_dtc: list[str]
    mil: bool | None
    fuel_type: str | None
    profile: str | None
    state: str | None
    latest: IngestSample | None


class DeviceSamples(BaseModel):
    device_id: str
    kind: DeviceKind
    samples: list[IngestSample]
    dtc: list[str]
    ground_truth: dict | None


class FromDeviceRequest(BaseModel):
    vehicle_id: int
    device_id: str = Field(min_length=1, max_length=64)
    window: int = Field(default=60, ge=5, le=600)       # most recent N samples
    max_age_s: float = Field(default=120, gt=0, le=3600)  # reject stale buffers


class LiveSimulationResponse(BaseModel):
    ok: bool = True
