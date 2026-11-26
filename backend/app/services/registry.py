"""Customers and registered vehicles."""
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.auth import AuthUser, can_access
from app.core.errors import AppError
from app.core.security import encrypt_cin, mask_cin
from app.models import Customer, Vehicle, VehicleSpec
from app.schemas.customer import CustomerCreate, CustomerOut
from app.schemas.vehicle import VehicleCreate, VehicleOut
from app.services.catalog import to_spec_out


def to_customer_out(c: Customer) -> CustomerOut:
    return CustomerOut(id=c.id, full_name=c.full_name, cin_masked=mask_cin(c.cin_last4), is_demo=c.is_demo, created_at=c.created_at)


def to_vehicle_out(v: Vehicle) -> VehicleOut:
    return VehicleOut(
        id=v.id, spec=to_spec_out(v.spec), customer=to_customer_out(v.customer), manufacturing_year=v.manufacturing_year,
        matricule=v.matricule, registration_card_number=v.registration_card_number, vin=v.vin,
        is_demo=v.is_demo, created_at=v.created_at)


def scoped(stmt, column, user: AuthUser | None):
    """Restrict a SELECT to the caller's own records (technicians). Admins / apikey roles / internal callers see all."""
    if user is None or user.sees_all:
        return stmt
    return stmt.where(column == user.uid)


def get_accessible(db: Session, model, obj_id: int, user: AuthUser | None, code: str, label: str):
    """Fetch a record or raise 404. A foreign record is indistinguishable from a missing one (no existence leak)."""
    obj = db.get(model, obj_id)
    if not obj or (user is not None and not can_access(user, obj.owner_uid)):
        raise AppError(404, code, f"{label} {obj_id} does not exist.")
    return obj


def create_customer(db: Session, data: CustomerCreate, is_demo: bool = False, user: AuthUser | None = None) -> Customer:
    c = Customer(full_name=data.full_name, cin_encrypted=encrypt_cin(data.cin), cin_last4=data.cin[-4:], is_demo=is_demo,
                 owner_uid=user.owner_id if user else None)
    db.add(c)
    db.commit()
    return c


def create_vehicle(db: Session, data: VehicleCreate, is_demo: bool = False, user: AuthUser | None = None) -> Vehicle:
    spec = db.get(VehicleSpec, data.spec_id)
    if not spec:
        raise AppError(404, "spec_not_found", f"Vehicle catalog entry {data.spec_id} does not exist.")
    customer = db.get(Customer, data.customer_id)
    if not customer or (user is not None and not can_access(user, customer.owner_uid)):
        raise AppError(404, "customer_not_found", f"Customer {data.customer_id} does not exist.")
    if not (spec.year_from <= data.manufacturing_year <= spec.year_to):
        raise AppError(422, "year_out_of_range",
                       f"{spec.brand} {spec.model} ({spec.fuel_type}, {spec.displacement_cc} cc) is catalogued for "
                       f"{spec.year_from}-{spec.year_to}; got {data.manufacturing_year}.")
    v = Vehicle(spec_id=spec.id, customer_id=data.customer_id, manufacturing_year=data.manufacturing_year,
                matricule=data.matricule, registration_card_number=data.registration_card_number, vin=data.vin, is_demo=is_demo,
                owner_uid=customer.owner_uid if user is None else (user.owner_id or customer.owner_uid))
    db.add(v)
    db.commit()
    db.refresh(v)
    return v


def list_vehicles(db: Session, brand: str | None, model: str | None, q: str | None, limit: int, offset: int, user: AuthUser | None = None):
    stmt = scoped(select(Vehicle).join(VehicleSpec), Vehicle.owner_uid, user)
    if brand:
        stmt = stmt.where(func.lower(VehicleSpec.brand) == brand.lower())
    if model:
        stmt = stmt.where(func.lower(VehicleSpec.model) == model.lower())
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Vehicle.matricule).like(like), func.lower(VehicleSpec.model).like(like),
                              func.lower(VehicleSpec.brand).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Vehicle.id.desc()).limit(limit).offset(offset)).unique().all()
    return rows, total
