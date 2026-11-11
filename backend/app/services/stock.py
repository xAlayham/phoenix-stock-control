"""Recording stock movements.

Every movement goes through `_post`, which follows the same steps:

1. Check the item exists and is active.
2. Lock the item's balance row (SELECT ... FOR UPDATE). Any other transaction
   moving the same item waits here until this one commits or rolls back, so two
   movements can never read the same old balance and overwrite each other.
3. Work out the movement's cost and value from the locked balance. Stock going
   out is checked against the quantity on hand here, after the lock, so two
   withdrawals can't both pass the check.
4. Insert the ledger entry and update the balance, in the same transaction.

These functions flush but don't commit: the caller owns the transaction.
"""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.errors import AppError
from app.models import EntryType, Item, ItemBalance, StockLedgerEntry

COST_PLACES = Decimal("0.0001")
VALUE_PLACES = Decimal("0.0000001")  # matches NUMERIC(24, 7)


def business_today() -> date:
    return datetime.now(ZoneInfo(settings.business_timezone)).date()


def average_cost(balance: ItemBalance | None) -> Decimal | None:
    """Weighted average cost per unit, or None when there is no stock to average."""
    if balance is None:
        return None
    return average_of(balance.quantity, balance.total_value)


def average_of(quantity: Decimal, value: Decimal) -> Decimal | None:
    if quantity == 0:
        return None
    return (value / quantity).quantize(COST_PLACES, ROUND_HALF_UP)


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


def record_adjustment(
    session: Session,
    item_id: int,
    quantity: Decimal,
    note: str,
    unit_cost: Decimal | None = None,
    occurred_on: date | None = None,
) -> StockLedgerEntry:
    """A correction: positive for stock found, negative for stock lost.

    Stock going out leaves at the current average cost. Stock coming in uses
    `unit_cost` if given, otherwise the current average cost.
    """
    return _post(session, item_id, EntryType.ADJUSTMENT, quantity, unit_cost, occurred_on, note)


def record_delivery(
    session: Session,
    item_id: int,
    quantity: Decimal,
    occurred_on: date,
    delivery_note_line_id: int,
) -> StockLedgerEntry:
    """Stock leaving on a confirmed delivery note, at the current average cost.

    `quantity` is the positive amount delivered; the entry stores it negative.
    """
    return _post(
        session,
        item_id,
        EntryType.DELIVERY,
        -quantity,
        None,
        occurred_on,
        None,
        delivery_note_line_id=delivery_note_line_id,
    )


def record_delivery_reversal(
    session: Session, delivery: StockLedgerEntry, occurred_on: date, note: str | None = None
) -> StockLedgerEntry:
    """Bring a delivered quantity back, at exactly the cost it left at.

    The stock returns at the delivery's own unit cost and value, not today's
    average: returning it at today's average would invent or lose stock value
    (docs/design/ledger.md, step 5). Allowed for an inactive item too, since
    undoing a delivery is a correction, not new trading.
    """
    return _post(
        session,
        delivery.item_id,
        EntryType.DELIVERY_REVERSAL,
        -delivery.quantity,
        delivery.unit_cost,
        occurred_on,
        note,
        delivery_note_line_id=delivery.delivery_note_line_id,
        reverses_entry_id=delivery.id,
        exact_value=-delivery.value,
        allow_inactive=True,
    )


def lock_balances(session: Session, item_ids: list[int]) -> dict[int, ItemBalance]:
    """Lock several items' balance rows, always in ascending item id order.

    Everything that locks more than one item goes through here. With one fixed
    order, two transactions can never each hold a row the other is waiting
    for (a deadlock): whoever gets the lowest id first gets the rest after it.
    """
    return {item_id: _lock_balance(session, item_id) for item_id in sorted(set(item_ids))}


def _post(
    session: Session,
    item_id: int,
    entry_type: EntryType,
    quantity: Decimal,
    unit_cost: Decimal | None,
    occurred_on: date | None,
    note: str | None,
    *,
    delivery_note_line_id: int | None = None,
    reverses_entry_id: int | None = None,
    exact_value: Decimal | None = None,
    allow_inactive: bool = False,
) -> StockLedgerEntry:
    item = get_item_or_404(session, item_id)
    if not item.is_active and not allow_inactive:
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

    if exact_value is not None:
        # A reversal carries the exact value of what it undoes.
        value = exact_value
    elif quantity > 0:
        unit_cost, value = _incoming(balance, quantity, unit_cost)
    else:
        unit_cost, value = _outgoing(balance, quantity)

    entry = StockLedgerEntry(
        item_id=item_id,
        entry_type=entry_type,
        quantity=quantity,
        unit_cost=unit_cost,
        value=value,
        occurred_on=occurred_on,
        note=note,
        delivery_note_line_id=delivery_note_line_id,
        reverses_entry_id=reverses_entry_id,
    )
    session.add(entry)
    balance.quantity += quantity
    balance.total_value += value
    session.flush()
    return entry


def _incoming(
    balance: ItemBalance, quantity: Decimal, unit_cost: Decimal | None
) -> tuple[Decimal, Decimal]:
    """Cost and value of stock coming in. Without a given cost, use the average."""
    if unit_cost is None:
        unit_cost = average_cost(balance)
        if unit_cost is None:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "unit_cost_required",
                "A unit cost is needed when the item has no stock to take the average from",
            )
    return unit_cost, quantity * unit_cost  # exact: 3 + 4 decimal places fit in 7


def _outgoing(balance: ItemBalance, quantity: Decimal) -> tuple[Decimal, Decimal]:
    """Cost and value of stock going out (quantity is negative), at the average cost."""
    remaining = balance.quantity + quantity
    if remaining < 0:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "insufficient_stock",
            f"Only {balance.quantity} in stock, can't take out {-quantity}",
        )
    unit_cost = average_cost(balance)
    assert unit_cost is not None  # balance.quantity > 0, or remaining would be negative
    if remaining == 0:
        # The last of the stock takes all the value that is left, so an empty item
        # is worth exactly 0 and no rounding leftovers build up.
        return unit_cost, -balance.total_value
    # The exact share of the total value. With enough precision for the largest
    # NUMERIC values, then rounded once to the column's 7 decimal places.
    with localcontext() as ctx:
        ctx.prec = 60
        share = balance.total_value * quantity / balance.quantity
    return unit_cost, share.quantize(VALUE_PLACES, ROUND_HALF_UP)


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


@dataclass
class Movement:
    """A ledger entry plus the item's balance right after it."""

    entry: StockLedgerEntry
    balance_quantity: Decimal
    balance_value: Decimal


def list_movements(
    session: Session, item_id: int, limit: int, before_id: int | None = None
) -> tuple[list[Movement], int | None]:
    """An item's movements, newest first, `limit` at a time.

    Returns the page and the `before_id` for the next (older) page, or None when
    there are no more. The balances are running totals in entry order, the same
    order costs are applied in.
    """
    get_item_or_404(session, item_id)

    # The window function sums each entry with every older entry (by id), giving
    # the balance after it. SQL computes window functions before ORDER BY and
    # LIMIT, so the totals cover the whole history even though only one page is
    # returned. Skipping newer entries (id < before_id) is safe: an entry's total
    # only depends on older ones.
    stmt = (
        select(
            StockLedgerEntry,
            func.sum(StockLedgerEntry.quantity)
            .over(order_by=StockLedgerEntry.id)
            .label("balance_quantity"),
            func.sum(StockLedgerEntry.value)
            .over(order_by=StockLedgerEntry.id)
            .label("balance_value"),
        )
        .where(StockLedgerEntry.item_id == item_id)
        .order_by(StockLedgerEntry.id.desc())
        .limit(limit + 1)  # one extra row tells us whether an older page exists
    )
    if before_id is not None:
        stmt = stmt.where(StockLedgerEntry.id < before_id)
    rows = session.execute(stmt).all()
    page = [Movement(row[0], row.balance_quantity, row.balance_value) for row in rows[:limit]]
    next_before_id = page[-1].entry.id if len(rows) > limit else None
    return page, next_before_id
