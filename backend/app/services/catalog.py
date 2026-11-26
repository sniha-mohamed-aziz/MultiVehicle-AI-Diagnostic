"""Vehicle catalog: seeding from CSV, queries, and honest capability metadata."""
import csv
import json
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.registry import get_ai_provider
from app.core.config import get_settings
from app.models import VehicleSpec
from app.schemas.vehicle import DatasetCoverage, SupportedParameters, VehicleSpecOut, VisualAsset

log = logging.getLogger("app.catalog")


def seed_catalog(db: Session) -> int:
    """Load CSV catalog rows that are not in the database yet (idempotent; adds new rows to an existing DB)."""
    path = Path(get_settings().catalog_csv)
    if not path.exists():
        log.warning("Catalog CSV not found at %s", path)
        return 0
    existing = {(s.brand, s.model, s.fuel_type, s.displacement_cc, s.year_from, s.year_to) for s in db.scalars(select(VehicleSpec))}
    n = 0
    with path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            key = (row["brand"], row["model"], row["fuel_type"], int(row["displacement_cc"]), int(row["year_from"]), int(row["year_to"]))
            if key in existing:
                continue
            db.add(VehicleSpec(
                brand=row["brand"], model=row["model"], year_from=key[4], year_to=key[5],
                fuel_type=row["fuel_type"], engine_type=row["engine_type"], displacement_cc=key[3], cylinders=int(row["cylinders"]),
            ))
            n += 1
    if n:
        db.commit()
        log.info("Seeded %d vehicle catalog entries", n)
    return n


def _model_assets() -> dict:
    path = Path(get_settings().model_assets_json)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("assets", {})
    except (OSError, ValueError):
        log.warning("Could not read model assets file")
        return {}


def _visual(spec: VehicleSpec) -> VisualAsset:
    asset = _model_assets().get(f"{spec.brand}|{spec.model}")
    if asset and asset.get("url"):
        return VisualAsset(mode="exact", url=asset["url"], component_map=asset.get("component_map", {}),
                           license=asset.get("license"), yaw_deg=float(asset.get("yaw_deg", 90.0)), note=f"Licensed 3D model of the {spec.brand} {spec.model}. License: {asset.get('license', 'not specified')}")
    return VisualAsset(
        mode="generic",
        note=f"No 3D model of the {spec.brand} {spec.model} is available yet. A generic reference body is shown; "
             "it is NOT this vehicle's exact shape.")


def to_spec_out(spec: VehicleSpec) -> VehicleSpecOut:
    provider = get_ai_provider()
    limitations = [
        "No trained AI model is integrated: analysis uses a rule-based DEMO provider.",
        "No dataset coverage for this engine yet; thresholds are generic OBD-II heuristics.",
        "Sensor data is simulated. Real OBD-II acquisition is not implemented.",
    ]
    if spec.fuel_type.lower() == "diesel":
        limitations.append("Oxygen-sensor analysis is not applied to diesel engines.")
    return VehicleSpecOut(
        id=spec.id, brand=spec.brand, model=spec.model, year_from=spec.year_from, year_to=spec.year_to,
        fuel_type=spec.fuel_type, engine_type=spec.engine_type, displacement_cc=spec.displacement_cc,
        displacement_l=round(spec.displacement_cc / 1000, 1), cylinders=spec.cylinders, source=spec.source,
        supported_parameters=SupportedParameters(
            recorded=provider.recorded_parameters(spec.fuel_type), analyzed=provider.analyzed_parameters(spec.fuel_type)),
        dataset_coverage=DatasetCoverage(status="none", note="No vehicle dataset is integrated yet."),
        limitations=limitations, visual=_visual(spec),
    )
