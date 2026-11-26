"""Clearly-labelled DEMO records (is_demo=true). Diagnostics are produced by the real pipeline."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Customer, VehicleSpec
from app.schemas.ai import SensorSample
from app.schemas.customer import CustomerCreate
from app.schemas.diagnostic import DiagnosticCreate
from app.schemas.vehicle import VehicleCreate
from app.services import registry, reports
from app.services.diagnostics import run_diagnostic
from app.services.simulation import generate_sample

log = logging.getLogger("app.seed")

# (customer, fictitious CIN, brand, model, fuel, year, matricule, card, scenario, dtc, days_ago, report?)
_DEMO = [
    ("DEMO Client A", "00000001", "BMW", "3 Series", "Diesel", 2021, "100 TUN 0001", "CG-DEMO-0001", "overheating", ["P0217"], 2, True),
    ("DEMO Client B", "00000002", "Peugeot", "308", "Diesel", 2019, "100 TUN 0002", "CG-DEMO-0002", "normal", [], 5, True),
    ("DEMO Client C", "00000003", "Renault", "Clio", "Petrol", 2020, "100 TUN 0003", "CG-DEMO-0003", "rough_idle", [], 9, False),
    ("DEMO Client D", "00000004", "Volkswagen", "Golf", "Petrol", 2019, "100 TUN 0004", "CG-DEMO-0004", "lean_mixture", ["P0171"], 21, True),
]
_EXTRA = [(0, "normal", 35), (1, "normal", 52), (2, "rough_idle", 74), (3, "normal", 98), (0, "normal", 120), (1, "normal", 150)]


def _samples(scenario: str, fuel: str, n: int = 12) -> list[SensorSample]:
    return [SensorSample(**generate_sample(scenario, i, fuel)) for i in range(n)]


def seed_demo_data(db: Session) -> None:
    if db.scalar(select(func.count(Customer.id)).where(Customer.is_demo.is_(True))):
        return
    now = datetime.now(timezone.utc)
    vehicles = []
    for name, cin, brand, model, fuel, year, mat, card, *_ in _DEMO:
        spec = db.scalar(select(VehicleSpec).where(VehicleSpec.brand == brand, VehicleSpec.model == model, VehicleSpec.fuel_type == fuel,
                                                   VehicleSpec.year_from <= year, VehicleSpec.year_to >= year).order_by(VehicleSpec.id))
        if not spec:
            continue
        c = registry.create_customer(db, CustomerCreate(full_name=name, cin=cin), is_demo=True)
        vehicles.append((registry.create_vehicle(db, VehicleCreate(customer_id=c.id, spec_id=spec.id, manufacturing_year=year, matricule=mat,
                                                                   registration_card_number=card), is_demo=True), fuel))
    for idx, row in enumerate(_DEMO[: len(vehicles)]):
        v, fuel = vehicles[idx]
        d = run_diagnostic(db, DiagnosticCreate(vehicle_id=v.id, data_source="simulated", scenario=row[8], samples=_samples(row[8], fuel), dtc_codes=row[9]),
                           created_at=now - timedelta(days=row[10], hours=1), is_demo=True)
        if row[11]:
            reports.generate_report(db, d.id)
    for vi, scenario, days in _EXTRA:
        if vi < len(vehicles):
            v, fuel = vehicles[vi]
            run_diagnostic(db, DiagnosticCreate(vehicle_id=v.id, data_source="simulated", scenario=scenario, samples=_samples(scenario, fuel)),
                           created_at=now - timedelta(days=days, hours=3), is_demo=True)
    log.info("Seeded DEMO data: %d vehicles", len(vehicles))
