from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ReportOut(BaseModel):
    id: int
    reference: str
    diagnostic_id: int
    verification_code: str
    verification_url: str
    pdf_sha256: str
    created_at: datetime


class VerifyOut(BaseModel):
    """Public payload. Contains NO personal data (no owner name, CIN, matricule, VIN)."""

    valid: bool
    reference: str
    issued_at: datetime
    vehicle_brand: str
    vehicle_model: str
    vehicle_year: int
    severity: str
    analysis_mode: str
    data_source: str
    integrity: Literal["match", "mismatch", "file_missing"]
