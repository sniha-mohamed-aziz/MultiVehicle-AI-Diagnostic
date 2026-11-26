from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.vehicle import utcnow


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    # CIN is stored encrypted; only the last 4 digits are kept in clear for masking.
    cin_encrypted: Mapped[str] = mapped_column(String(300))
    cin_last4: Mapped[str] = mapped_column(String(4))
    owner_uid: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
