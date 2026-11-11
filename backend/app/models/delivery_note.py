from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.customer import Customer
from app.models.item import Item

MAX_LINES = 8  # the client's paper template has room for 8 items


class DeliveryNoteStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class DeliveryNote(Base):
    """A delivery to a customer. Drafts are editable and move no stock.

    Confirming (ticket 5b) deducts stock and assigns the next number. A
    cancelled note keeps its number, so the sequence never has gaps.
    """

    __tablename__ = "delivery_notes"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'confirmed', 'cancelled')", name="status_valid"),
        # The state machine's backstop: drafts have no number, everything else has one.
        CheckConstraint("(status = 'draft') = (number IS NULL)", name="number_only_once_confirmed"),
        # A confirmed note keeps the customer's name as it was printed on it.
        CheckConstraint(
            "status = 'draft' OR (customer_name IS NOT NULL AND confirmed_at IS NOT NULL)",
            name="confirmed_has_snapshot",
        ),
        # Cancelled exactly when it has a cancellation time and reason.
        CheckConstraint(
            "(status = 'cancelled')"
            " = (cancelled_at IS NOT NULL AND cancellation_reason IS NOT NULL)",
            name="cancelled_has_reason",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[int | None] = mapped_column(unique=True)
    status: Mapped[str] = mapped_column(String(16), server_default=DeliveryNoteStatus.DRAFT)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    po_number: Mapped[str] = mapped_column(String(64))
    delivery_date: Mapped[date] = mapped_column(Date)
    delivery_location: Mapped[str | None] = mapped_column(Text)
    # Set when confirmed: the customer's name at that moment, so a reprint
    # matches the paper copy even if the customer is renamed later.
    customer_name: Mapped[str | None] = mapped_column(String(200))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    customer: Mapped[Customer] = relationship(lazy="joined")
    lines: Mapped[list["DeliveryNoteLine"]] = relationship(
        back_populates="delivery_note",
        order_by="DeliveryNoteLine.line_no",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class DeliveryNoteLine(Base):
    """One item on a delivery note, with the sale price agreed for this customer."""

    __tablename__ = "delivery_note_lines"
    __table_args__ = (
        # line_no 1..8 plus "unique per note" means a 9th line has no number left:
        # the database itself enforces the 8-line limit.
        CheckConstraint(f"line_no BETWEEN 1 AND {MAX_LINES}", name="line_no_in_range"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
        UniqueConstraint("delivery_note_id", "line_no", name="uq_delivery_note_lines_line_no"),
        UniqueConstraint("delivery_note_id", "item_id", name="uq_delivery_note_lines_item"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    delivery_note_id: Mapped[int] = mapped_column(
        ForeignKey("delivery_notes.id", ondelete="CASCADE")
    )
    line_no: Mapped[int] = mapped_column(SmallInteger)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 4))

    delivery_note: Mapped[DeliveryNote] = relationship(back_populates="lines")
    item: Mapped[Item] = relationship(lazy="joined")
