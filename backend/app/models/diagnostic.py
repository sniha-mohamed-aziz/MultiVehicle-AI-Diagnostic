from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.vehicle import Vehicle, utcnow


class Diagnostic(Base):
    __tablename__ = "diagnostics"

    id: Mapped[int] = mapped_column(primary_key=True)
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="completed")
    data_source: Mapped[str] = mapped_column(String(20))
    scenario: Mapped[str | None] = mapped_column(String(40), nullable=True)
    severity: Mapped[str] = mapped_column(String(10), default="none", index=True)
    fault_count: Mapped[int] = mapped_column(Integer, default=0)
    samples: Mapped[list] = mapped_column(JSON, default=list)
    sensor_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    dtc_codes: Mapped[list] = mapped_column(JSON, default=list)
    ai_result: Mapped[dict] = mapped_column(JSON, default=dict)
    owner_uid: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    owner_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    vehicle: Mapped[Vehicle] = relationship(lazy="joined")
    report: Mapped["Report | None"] = relationship(back_populates="diagnostic", lazy="joined", uselist=False)  # noqa: F821
