"""Structured input/output of the AI diagnostic layer (provider-agnostic)."""
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import Localized

Severity = Literal["none", "info", "warning", "critical"]
ComponentId = Literal["engine", "cooling", "intake", "fuel", "exhaust", "ecu"]
ComponentStatus = Literal["ok", "warning", "critical", "not_evaluated"]

SENSOR_PARAMS: dict[str, dict] = {
    "rpm": {"unit": "rpm", "en": "Engine speed", "fr": "Régime moteur"},
    "coolant_temp_c": {"unit": "°C", "en": "Coolant temperature", "fr": "Température du liquide de refroidissement"},
    "engine_load_pct": {"unit": "%", "en": "Engine load", "fr": "Charge moteur"},
    "speed_kmh": {"unit": "km/h", "en": "Vehicle speed", "fr": "Vitesse du véhicule"},
    "throttle_pct": {"unit": "%", "en": "Throttle position", "fr": "Position du papillon"},
    "maf_gps": {"unit": "g/s", "en": "Mass air flow (MAF)", "fr": "Débit d'air massique (MAF)"},
    "map_kpa": {"unit": "kPa", "en": "Manifold pressure (MAP)", "fr": "Pression d'admission (MAP)"},
    "fuel_pressure_kpa": {"unit": "kPa", "en": "Fuel pressure", "fr": "Pression de carburant"},
    "o2_b1s1_v": {"unit": "V", "en": "O2 sensor B1S1", "fr": "Sonde O2 B1S1"},
    "o2_b1s2_v": {"unit": "V", "en": "O2 sensor B1S2", "fr": "Sonde O2 B1S2"},
}

COMPONENTS: dict[str, Localized] = {
    "engine": Localized(en="Engine block", fr="Bloc moteur"),
    "cooling": Localized(en="Cooling system", fr="Système de refroidissement"),
    "intake": Localized(en="Air intake", fr="Admission d'air"),
    "fuel": Localized(en="Fuel system", fr="Circuit de carburant"),
    "exhaust": Localized(en="Exhaust & catalyst", fr="Échappement et catalyseur"),
    "ecu": Localized(en="Engine control unit", fr="Calculateur moteur"),
}


class SensorSample(BaseModel):
    """One OBD-II style snapshot. Every field optional; bounds reject physically absurd values."""

    rpm: float | None = Field(default=None, ge=0, le=12000)
    coolant_temp_c: float | None = Field(default=None, ge=-50, le=200)
    engine_load_pct: float | None = Field(default=None, ge=0, le=100)
    speed_kmh: float | None = Field(default=None, ge=0, le=400)
    throttle_pct: float | None = Field(default=None, ge=0, le=100)
    maf_gps: float | None = Field(default=None, ge=0, le=700)
    map_kpa: float | None = Field(default=None, ge=0, le=400)
    fuel_pressure_kpa: float | None = Field(default=None, ge=0, le=300000)
    o2_b1s1_v: float | None = Field(default=None, ge=0, le=1.5)
    o2_b1s2_v: float | None = Field(default=None, ge=0, le=1.5)


class SensorStat(BaseModel):
    mean: float
    min: float
    max: float
    std: float
    count: int
    unit: str


class VehicleContext(BaseModel):
    brand: str
    model: str
    year: int
    fuel_type: str
    engine_type: str
    displacement_cc: int
    cylinders: int


class AIRequest(BaseModel):
    vehicle: VehicleContext
    samples: list[SensorSample]
    aggregates: dict[str, SensorStat]
    dtc_codes: list[str]
    data_source: str


class Evidence(BaseModel):
    parameter: str
    observed: float | None = None
    unit: str = ""
    threshold: Localized | None = None
    note: Localized


class Fault(BaseModel):
    id: str
    title: Localized
    severity: Severity
    basis: Literal["rule", "dtc", "model"]
    component_ids: list[ComponentId]
    related_dtc: list[str] = []
    evidence: list[Evidence] = []
    possible_causes: list[Localized] = []
    recommendations: list[Localized] = []
    confidence: float | None = None  # always None for the mock provider


class ComponentState(BaseModel):
    id: ComponentId
    label: Localized
    status: ComponentStatus
    fault_ids: list[str] = []


class AIResult(BaseModel):
    provider: str
    mode: Literal["DEMO", "MODEL", "NOT_AVAILABLE"]
    is_trained_model: bool
    confidence: float | None  # None => no calibrated model confidence exists
    overall_severity: Severity
    summary: Localized
    faults: list[Fault]
    components: list[ComponentState]
    analyzed_parameters: list[str]
    limitations: list[Localized]
