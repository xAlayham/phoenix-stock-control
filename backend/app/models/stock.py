from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class EntryType(StrEnum):
    OPENING = "opening"
    RECEIPT = "receipt"
    DELIVERY = "delivery"
    DELIVERY_REVERSAL = "delivery_reversal"
    ADJUSTMENT = "adjustment"


_ENTRY_TYPES_SQL = ", ".join(f"'{t.value}'" for t in EntryType)


class StockLedgerEntry(Base):
    """One stock movement. Rows are only ever inserted, never updated or deleted.

    `quantity` is signed: positive in, negative out. `unit_cost` is the cost per
    unit of this movement: the purchase cost for stock coming in, the average
    cost at that moment for stock going out. So the value of an entry is always
    quantity * unit_cost, and an item's stock value is the sum of those.
    """

    __tablename__ = "stock_ledger_entries"
    __table_args__ = (
        CheckConstraint(f"entry_type IN ({_ENTRY_TYPES_SQL})", name="entry_type_valid"),
        CheckConstraint(
            "(entry_type IN ('opening', 'receipt', 'delivery_reversal') AND quantity > 0)"
            " OR (entry_type = 'delivery' AND quantity < 0)"
            " OR (entry_type = 'adjustment' AND quantity <> 0)",
            name="quantity_sign_matches_type",
        ),
        CheckConstraint("unit_cost >= 0", name="unit_cost_non_negative"),
        Index("ix_stock_ledger_entries_item_id_id", "item_id", "id"),
        # At most one opening entry per item, enforced by the database.
        Index(
            "uq_stock_ledger_entries_one_opening_per_item",
            "item_id",
            unique=True,
            postgresql_where=text("entry_type = 'opening'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    entry_type: Mapped[str] = mapped_column(String(32))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    occurred_on: Mapped[date] = mapped_column(Date)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    note: Mapped[str | None] = mapped_column(Text)


class ItemBalance(Base):
    """Cached current stock of one item, updated in the same transaction as each entry.

    Always rebuildable from the ledger: quantity = SUM(quantity) and
    total_value = SUM(quantity * unit_cost). It exists for three reasons:
    reading stock without summing the ledger, a CHECK that quantity never goes
    below zero (a CHECK can't look across rows), and one row per item to lock
    so movements for the same item happen one at a time.

    total_value has 7 decimal places so that quantity (3) * unit_cost (4) is
    stored exactly, with no rounding.
    """

    __tablename__ = "item_balances"
    __table_args__ = (CheckConstraint("quantity >= 0", name="quantity_non_negative"),)

    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), server_default="0")
    total_value: Mapped[Decimal] = mapped_column(Numeric(24, 7), server_default="0")
