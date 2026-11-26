from fastapi import APIRouter, Query, status
from sqlalchemy import func, select

from app.api.dependencies import DB, CurrentUser, Limit, Offset, MirrorDep, Writer
from app.services import audit
from app.core.errors import AppError
from app.models import Vehicle, VehicleSpec
from app.schemas.common import Page
from app.schemas.vehicle import BrandOut, ModelOut, VehicleCreate, VehicleOut, VehicleSpecOut
from app.services import registry
from app.services.catalog import to_spec_out

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.get("/brands", response_model=list[BrandOut], summary="Catalog manufacturers")
def brands(db: DB):
    rows = db.execute(select(VehicleSpec.brand, func.count(func.distinct(VehicleSpec.model))).group_by(VehicleSpec.brand).order_by(VehicleSpec.brand))
    return [BrandOut(name=b, model_count=n) for b, n in rows]


@router.get("/models", response_model=list[ModelOut], summary="Catalog models of a manufacturer")
def models(db: DB, brand: str = Query(min_length=1)):
    rows = db.execute(
        select(VehicleSpec.brand, VehicleSpec.model, func.min(VehicleSpec.year_from), func.max(VehicleSpec.year_to))
        .where(func.lower(VehicleSpec.brand) == brand.lower()).group_by(VehicleSpec.brand, VehicleSpec.model).order_by(VehicleSpec.model)).all()
    if not rows:
        raise AppError(404, "brand_not_found", f"No catalog entries for brand '{brand}'.")
    return [ModelOut(brand=b, model=m, year_min=lo, year_max=hi) for b, m, lo, hi in rows]


@router.get("/catalog", response_model=list[VehicleSpecOut], summary="Catalog engine options (filterable)")
def catalog(db: DB, brand: str | None = None, model: str | None = None, year: int | None = None, fuel_type: str | None = None):
    stmt = select(VehicleSpec)
    if brand:
        stmt = stmt.where(func.lower(VehicleSpec.brand) == brand.lower())
    if model:
        stmt = stmt.where(func.lower(VehicleSpec.model) == model.lower())
    if year:
        stmt = stmt.where(VehicleSpec.year_from <= year, VehicleSpec.year_to >= year)
    if fuel_type:
        stmt = stmt.where(func.lower(VehicleSpec.fuel_type) == fuel_type.lower())
    rows = db.scalars(stmt.order_by(VehicleSpec.brand, VehicleSpec.model, VehicleSpec.fuel_type, VehicleSpec.displacement_cc)).all()
    return [to_spec_out(s) for s in rows]


@router.get("/", response_model=Page[VehicleOut], summary="Registered vehicles (own records; admins see all)")
def list_vehicles(db: DB, user: CurrentUser, brand: str | None = None, model: str | None = None, q: str | None = None, limit: Limit = 20, offset: Offset = 0):
    rows, total = registry.list_vehicles(db, brand, model, q, limit, offset, user)
    return Page(items=[registry.to_vehicle_out(v) for v in rows], total=total, limit=limit, offset=offset)


@router.get("/{vehicle_id}", response_model=VehicleOut, summary="One registered vehicle")
def get_vehicle(vehicle_id: int, db: DB, user: CurrentUser):
    return registry.to_vehicle_out(registry.get_accessible(db, Vehicle, vehicle_id, user, "vehicle_not_found", "Vehicle"))


@router.post("/", response_model=VehicleOut, status_code=status.HTTP_201_CREATED, summary="Register a vehicle")
def create_vehicle(payload: VehicleCreate, db: DB, user: Writer, mirror: MirrorDep):
    v = registry.create_vehicle(db, payload, user=user)
    audit.record(db, mirror, user, "vehicle.create", "vehicle", v.id)
    mirror.vehicle(v)
    return registry.to_vehicle_out(v)
