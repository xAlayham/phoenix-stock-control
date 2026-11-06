from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, func, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.unit import Unit


class Item(Base):
    """A stock item. `code` is the serial number printed as "Sr. No" on delivery notes."""

    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("code > 0", name="code_positive"),
        CheckConstraint("min_stock_level >= 0", name="min_stock_level_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[int] = mapped_column(unique=True)
    name_ar: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str] = mapped_column(String(200))
    unit_id: Mapped[int] = mapped_column(ForeignKey("units.id"))
    min_stock_level: Mapped[Decimal] = mapped_column(Numeric(14, 3), server_default="0")
    is_active: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    unit: Mapped[Unit] = relationship(lazy="joined")
