from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class VehicleSpec(Base):
    """Catalog entry: one engine option of one model over a year range."""

    __tablename__ = "vehicle_specs"

    id: Mapped[int] = mapped_column(primary_key=True)
    brand: Mapped[str] = mapped_column(String(60), index=True)
    model: Mapped[str] = mapped_column(String(80), index=True)
    year_from: Mapped[int] = mapped_column(Integer)
    year_to: Mapped[int] = mapped_column(Integer)
    fuel_type: Mapped[str] = mapped_column(String(20))
    engine_type: Mapped[str] = mapped_column(String(40))
    displacement_cc: Mapped[int] = mapped_column(Integer)
    cylinders: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(40), default="demo-catalog")


class Vehicle(Base):
    """A registered customer vehicle."""

    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(primary_key=True)
    spec_id: Mapped[int] = mapped_column(ForeignKey("vehicle_specs.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    manufacturing_year: Mapped[int] = mapped_column(Integer)
    matricule: Mapped[str] = mapped_column(String(30), index=True)
    registration_card_number: Mapped[str] = mapped_column(String(40))
    vin: Mapped[str | None] = mapped_column(String(17), nullable=True)
    owner_uid: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    spec: Mapped[VehicleSpec] = relationship(lazy="joined")
    customer: Mapped["Customer"] = relationship(lazy="joined")  # noqa: F821


__all__ = ["VehicleSpec", "Vehicle", "utcnow", "JSON"]
