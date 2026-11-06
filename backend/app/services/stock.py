"""Recording stock movements.

Every movement goes through `_post`, which follows the same steps:

1. Check the item exists and is active.
2. Lock the item's balance row (SELECT ... FOR UPDATE). Any other transaction
   moving the same item waits here until this one commits or rolls back, so two
   movements can never read the same old balance and overwrite each other.
3. Insert the ledger entry and update the balance, in the same transaction.

These functions flush but don't commit: the caller owns the transaction.
"""

from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import AppError
from app.models import EntryType, Item, ItemBalance, StockLedgerEntry

COST_PLACES = Decimal("0.0001")


def business_today() -> date:
    return datetime.now(ZoneInfo(settings.business_timezone)).date()


def average_cost(balance: ItemBalance | None) -> Decimal | None:
    """Weighted average cost per unit, or None when there is no stock to average."""
    if balance is None or balance.quantity == 0:
        return None
    return (balance.total_value / balance.quantity).quantize(COST_PLACES, ROUND_HALF_UP)


def get_balance(session: Session, item_id: int) -> ItemBalance | None:
    return session.get(ItemBalance, item_id)


def get_item_or_404(session: Session, item_id: int) -> Item:
    item = session.get(Item, item_id)
    if item is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "item_not_found", "Item not found")
    return item


def record_opening_stock(
    session: Session,
    item_id: int,
    quantity: Decimal,
    unit_cost: Decimal,
    occurred_on: date | None = None,
    note: str | None = None,
) -> StockLedgerEntry:
    """The stock an item starts with. Only allowed as the item's first movement."""
    return _post(session, item_id, EntryType.OPENING, quantity, unit_cost, occurred_on, note)


def record_receipt(
    session: Session,
    item_id: int,
    quantity: Decimal,
    unit_cost: Decimal,
    occurred_on: date | None = None,
    note: str | None = None,
) -> StockLedgerEntry:
    """Stock received from a purchase, at the cost per unit that was paid."""
    return _post(session, item_id, EntryType.RECEIPT, quantity, unit_cost, occurred_on, note)


def _post(
    session: Session,
    item_id: int,
    entry_type: EntryType,
    quantity: Decimal,
    unit_cost: Decimal,
    occurred_on: date | None,
    note: str | None,
) -> StockLedgerEntry:
    item = get_item_or_404(session, item_id)
    if not item.is_active:
        raise AppError(
            status.HTTP_409_CONFLICT, "item_inactive", "Stock can't move for an inactive item"
        )
    occurred_on = _check_date(occurred_on)

    balance = _lock_balance(session, item_id)

    if entry_type == EntryType.OPENING and _has_movements(session, item_id):
        raise AppError(
            status.HTTP_409_CONFLICT,
            "opening_stock_not_allowed",
            "Opening stock can only be an item's first movement",
        )

    entry = StockLedgerEntry(
        item_id=item_id,
        entry_type=entry_type,
        quantity=quantity,
        unit_cost=unit_cost,
        occurred_on=occurred_on,
        note=note,
    )
    session.add(entry)
    balance.quantity += quantity
    balance.total_value += quantity * unit_cost
    session.flush()
    return entry


def _check_date(occurred_on: date | None) -> date:
    today = business_today()
    if occurred_on is None:
        return today
    if occurred_on > today:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "date_in_future",
            "A movement can't be dated in the future",
        )
    return occurred_on


def _lock_balance(session: Session, item_id: int) -> ItemBalance:
    """Return the item's balance row, locked until the transaction ends.

    The row is created on the first movement. ON CONFLICT DO NOTHING makes that
    safe when two first movements race: one inserts, the other does nothing.
    """
    session.execute(
        insert(ItemBalance)
        .values(item_id=item_id)
        .on_conflict_do_nothing(index_elements=["item_id"])
    )
    return session.scalars(
        select(ItemBalance)
        .where(ItemBalance.item_id == item_id)
        .with_for_update()
        # Reload the values from the locked row even if the session already holds
        # this object: values read before the lock may be out of date.
        .execution_options(populate_existing=True)
    ).one()


def _has_movements(session: Session, item_id: int) -> bool:
    return session.scalar(select(exists().where(StockLedgerEntry.item_id == item_id))) is True
