from datetime import datetime

from sqlalchemy import DateTime, Sequence, String, Text, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# Customer codes are handed out by the database, so a customer typed in on the
# fly while making a delivery note gets one too. A sequence can skip numbers
# (e.g. when an insert is rolled back), which is fine for codes.
customer_code_seq = Sequence("customer_code_seq")


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[int] = mapped_column(
        customer_code_seq, server_default=customer_code_seq.next_value(), unique=True
    )
    name: Mapped[str] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(Text)
    contact_person: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(254))
    is_active: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
