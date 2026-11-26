import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.customer import CustomerOut

_VIN = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")


class BrandOut(BaseModel):
    name: str
    model_count: int


class ModelOut(BaseModel):
    brand: str
    model: str
    year_min: int
    year_max: int


class DatasetCoverage(BaseModel):
    status: Literal["none", "partial", "full"]
    note: str


class VisualAsset(BaseModel):
    """What the 3D viewer may show. mode='exact' only when a licensed model is registered."""

    mode: Literal["generic", "exact"]
    url: str | None = None
    component_map: dict[str, list[str]] = {}
    license: str | None = None
    yaw_deg: float = 90.0  # glTF models face +Z; 90 rotates the front to +X
    note: str


class SupportedParameters(BaseModel):
    recorded: list[str]
    analyzed: list[str]


class VehicleSpecOut(BaseModel):
    id: int
    brand: str
    model: str
    year_from: int
    year_to: int
    fuel_type: str
    engine_type: str
    displacement_cc: int
    displacement_l: float
    cylinders: int
    source: str
    supported_parameters: SupportedParameters
    dataset_coverage: DatasetCoverage
    limitations: list[str]
    visual: VisualAsset


class VehicleCreate(BaseModel):
    customer_id: int
    spec_id: int
    manufacturing_year: int = Field(ge=1980, le=2100)
    matricule: str = Field(min_length=3, max_length=30)
    registration_card_number: str = Field(min_length=3, max_length=40)
    vin: str | None = None

    @field_validator("matricule", "registration_card_number")
    @classmethod
    def _strip(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("vin")
    @classmethod
    def _vin(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if not _VIN.match(v):
            raise ValueError("VIN must be 17 characters (letters except I, O, Q, and digits)")
        return v


class VehicleOut(BaseModel):
    id: int
    spec: VehicleSpecOut
    customer: CustomerOut
    manufacturing_year: int
    matricule: str
    registration_card_number: str
    vin: str | None
    is_demo: bool
    created_at: datetime
