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

    `quantity` is signed: positive in, negative out. `value` is what the movement
    is worth in SAR, with the same sign, and is the source of truth for stock
    value: an item's total value is exactly SUM(value).

    `unit_cost` is the cost per unit, for display and per-unit profit: the
    purchase cost for stock coming in, the average cost (rounded to 4 places)
    for stock going out. For stock in, value = quantity * unit_cost exactly. For
    stock out, value is the item's exact share of its total value, which can
    differ from quantity * unit_cost by the rounding of unit_cost.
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
        # Deliveries (and their reversals) always point at the note line they belong to;
        # nothing else does.
        CheckConstraint(
            "(entry_type IN ('delivery', 'delivery_reversal'))"
            " = (delivery_note_line_id IS NOT NULL)",
            name="delivery_has_note_line",
        ),
        CheckConstraint(
            "(quantity > 0 AND value >= 0) OR (quantity < 0 AND value <= 0)",
            name="value_sign_matches_quantity",
        ),
        Index("ix_stock_ledger_entries_item_id_id", "item_id", "id"),
        # A reversal undoes exactly one entry, and each entry can be undone only once.
        CheckConstraint(
            "(entry_type = 'delivery_reversal') = (reverses_entry_id IS NOT NULL)",
            name="reversal_points_at_entry",
        ),
        # A note line is delivered at most once: a second confirmation can never
        # deduct the same line again, whatever the application does.
        Index(
            "uq_stock_ledger_entries_one_delivery_per_line",
            "delivery_note_line_id",
            unique=True,
            postgresql_where=text("entry_type = 'delivery'"),
        ),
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
    value: Mapped[Decimal] = mapped_column(Numeric(24, 7))
    occurred_on: Mapped[date] = mapped_column(Date)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    note: Mapped[str | None] = mapped_column(Text)
    delivery_note_line_id: Mapped[int | None] = mapped_column(ForeignKey("delivery_note_lines.id"))
    reverses_entry_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("stock_ledger_entries.id"), unique=True
    )


class ItemBalance(Base):
    """Cached current stock of one item, updated in the same transaction as each entry.

    Always rebuildable from the ledger: quantity = SUM(quantity) and
    total_value = SUM(value). It exists for three reasons:
    reading stock without summing the ledger, a CHECK that quantity never goes
    below zero (a CHECK can't look across rows), and one row per item to lock
    so movements for the same item happen one at a time.

    total_value has 7 decimal places so that quantity (3) * unit_cost (4) is
    stored exactly. When the last unit goes out, the outgoing value is set to
    exactly the remaining total_value, so an empty item is worth exactly 0.
    """

    __tablename__ = "item_balances"
    __table_args__ = (CheckConstraint("quantity >= 0", name="quantity_non_negative"),)

    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), server_default="0")
    total_value: Mapped[Decimal] = mapped_column(Numeric(24, 7), server_default="0")
