from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.ai.dtc import is_valid_format
from app.schemas.ai import AIResult, SensorSample, SensorStat
from app.schemas.common import Localized
from app.schemas.vehicle import VehicleOut

DataSource = Literal["simulated", "dataset", "wokwi", "obd_emulator", "real"]


class DiagnosticCreate(BaseModel):
    vehicle_id: int
    data_source: DataSource = "simulated"
    scenario: str | None = Field(default=None, max_length=40)
    samples: list[SensorSample] = Field(min_length=1, max_length=600)
    dtc_codes: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("dtc_codes")
    @classmethod
    def _dtc(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for c in v:
            c = c.strip().upper()
            if not is_valid_format(c):
                raise ValueError(f"'{c}' is not a valid DTC format (e.g. P0217)")
            if c not in out:
                out.append(c)
        return out


class DtcInfo(BaseModel):
    code: str
    known: bool
    description: Localized | None


class ReportBrief(BaseModel):
    id: int
    reference: str
    created_at: datetime


class DiagnosticOut(BaseModel):
    id: int
    vehicle: VehicleOut
    status: str
    data_source: DataSource
    scenario: str | None
    severity: str
    fault_count: int
    sample_count: int
    samples: list[SensorSample]
    sensor_summary: dict[str, SensorStat]
    dtc_codes: list[DtcInfo]
    ai_result: AIResult
    report: ReportBrief | None
    is_demo: bool
    created_at: datetime


class DiagnosticListItem(BaseModel):
    id: int
    created_at: datetime
    vehicle_id: int
    brand: str
    model: str
    year: int
    matricule: str
    status: str
    severity: str
    fault_count: int
    data_source: str
    is_demo: bool
    report_id: int | None
    report_reference: str | None


class MonthlyCount(BaseModel):
    month: str
    sessions: int
    faults: int


class StatsOut(BaseModel):
    total_vehicles: int
    total_sessions: int
    detected_faults: int
    critical_alerts: int
    severity_breakdown: dict[str, int]
    monthly: list[MonthlyCount]
    recent: list[DiagnosticListItem]
    latest: DiagnosticOut | None
    has_demo_data: bool
    ai_mode: str
