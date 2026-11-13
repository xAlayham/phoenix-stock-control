"""Delivery notes: drafts, confirming and cancelling.

The state machine lives here. A note moves only along these transitions:

    draft --confirm--> confirmed --cancel--> cancelled

Drafts can be edited and deleted. Anything else is refused with a coded error,
so no endpoint can quietly change a confirmed note.

Lock order. Anything that locks several rows takes them in this order, so two
transactions can never wait on each other in a circle (a deadlock):

    1. the delivery note
    2. item balances, by ascending item id (stock.lock_balances)
    3. the number counter
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import (
    DELIVERY_NOTE_COUNTER,
    Customer,
    DeliveryNote,
    DeliveryNoteLine,
    DeliveryNoteStatus,
    DocumentCounter,
    EntryType,
    Item,
    StockLedgerEntry,
)
from app.services import audit, stock
from app.services.stock import business_today

TRANSITIONS: dict[str, set[str]] = {
    DeliveryNoteStatus.DRAFT: {DeliveryNoteStatus.CONFIRMED},
    DeliveryNoteStatus.CONFIRMED: {DeliveryNoteStatus.CANCELLED},
    DeliveryNoteStatus.CANCELLED: set(),
}


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, set())


@dataclass
class LineInput:
    item_id: int
    quantity: Decimal
    unit_price: Decimal


@dataclass
class CustomerRef:
    """Either an existing customer's id, or a typed name (found or created)."""

    id: int | None = None
    name: str | None = None


def get_note_or_404(session: Session, note_id: int) -> DeliveryNote:
    note = session.get(DeliveryNote, note_id)
    if note is None:
        raise AppError(
            status.HTTP_404_NOT_FOUND, "delivery_note_not_found", "Delivery note not found"
        )
    return note


def create_draft(
    session: Session,
    customer: CustomerRef,
    po_number: str,
    lines: list[LineInput],
    delivery_date: date | None = None,
    delivery_location: str | None = None,
    actor_id: int | None = None,
) -> DeliveryNote:
    """`actor_id`: who is doing it, for the activity log of a customer created on the way."""
    resolved = _resolve_customer(session, customer, actor_id)
    note = DeliveryNote(
        status=DeliveryNoteStatus.DRAFT,
        customer=resolved,
        po_number=po_number,
        delivery_date=delivery_date or business_today(),
        # Where it's delivered is usually the customer's address; it can be overridden.
        delivery_location=delivery_location if delivery_location is not None else resolved.address,
    )
    note.lines = _build_lines(session, lines)
    session.add(note)
    session.flush()
    return note


def update_draft(
    session: Session,
    note: DeliveryNote,
    *,
    customer: CustomerRef | None = None,
    po_number: str | None = None,
    delivery_date: date | None = None,
    delivery_location: str | None = None,
    clear_location: bool = False,
    lines: list[LineInput] | None = None,
    actor_id: int | None = None,
) -> DeliveryNote:
    """Change a draft. Only the arguments given change; `lines` replaces all lines."""
    _require_draft(note, "edit")
    if customer is not None:
        note.customer = _resolve_customer(session, customer, actor_id)
    if po_number is not None:
        note.po_number = po_number
    if delivery_date is not None:
        note.delivery_date = delivery_date
    if delivery_location is not None or clear_location:
        note.delivery_location = delivery_location
    if lines is not None:
        # Remove the old lines first, so the new ones can reuse line numbers 1..n
        # without tripping the (note, line_no) unique constraint mid-update.
        note.lines.clear()
        session.flush()
        note.lines.extend(_build_lines(session, lines))
    session.flush()
    return note


def delete_draft(session: Session, note: DeliveryNote) -> None:
    """Drafts never touched stock, so they can simply be deleted."""
    _require_draft(note, "delete")
    session.delete(note)
    session.flush()


def confirm(session: Session, note_id: int) -> DeliveryNote:
    """Deduct every line's stock and give the note the next number, all or nothing.

    Runs in the caller's transaction. If anything fails (not enough stock, an
    inactive item), nothing is deducted and no number is used: the caller's
    rollback undoes the whole confirmation, counter increment included.
    """
    note = _lock_note(session, note_id)
    if not can_transition(note.status, DeliveryNoteStatus.CONFIRMED):
        raise AppError(
            status.HTTP_409_CONFLICT,
            "delivery_note_not_draft",
            f"Only a draft can be confirmed; this note is {note.status}",
        )
    if not note.lines:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "delivery_note_empty",
            "A delivery note needs at least one line to be confirmed",
        )
    if not note.customer.is_active:
        raise AppError(status.HTTP_409_CONFLICT, "customer_inactive", "This customer is inactive")
    inactive = [line.item.code for line in note.lines if not line.item.is_active]
    if inactive:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "item_inactive",
            "Some items on this note are inactive",
            details={"item_codes": inactive},
        )

    # A note dated in the future is confirmed as of today: stock can't move in the future.
    today = business_today()
    if note.delivery_date > today:
        note.delivery_date = today

    # Lock every item first (in id order), then check them all, so the error
    # lists every shortage at once and nothing is deducted unless all fit.
    balances = stock.lock_balances(session, [line.item_id for line in note.lines])
    shortages = [
        {
            "item_id": line.item_id,
            "item_code": line.item.code,
            "requested": line.quantity,
            "available": balances[line.item_id].quantity,
        }
        for line in note.lines
        if balances[line.item_id].quantity < line.quantity
    ]
    if shortages:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "insufficient_stock",
            "Not enough stock for some items on this note",
            details=shortages,
        )

    for line in sorted(note.lines, key=lambda line: line.item_id):
        stock.record_delivery(session, line.item_id, line.quantity, note.delivery_date, line.id)

    note.number = _next_number(session)
    note.status = DeliveryNoteStatus.CONFIRMED
    note.customer_name = note.customer.name  # as printed on this note, whatever happens later
    note.confirmed_at = func.now()
    session.flush()
    session.refresh(note)
    return note


def cancel(session: Session, note_id: int, reason: str) -> DeliveryNote:
    """Undo a confirmed note: every line's stock comes back, the number stays used.

    Each delivery entry gets a reversal entry at its original cost and value,
    dated today (when the stock actually came back). Nothing is deleted: the
    note, its number and its deliveries stay in the history, next to the
    entries that undo them. Same lock order as confirming: note, then items.
    """
    note = _lock_note(session, note_id)
    if not can_transition(note.status, DeliveryNoteStatus.CANCELLED):
        hint = (
            "delete it instead" if note.status == DeliveryNoteStatus.DRAFT else "already cancelled"
        )
        raise AppError(
            status.HTTP_409_CONFLICT,
            "delivery_note_not_confirmed",
            f"Only a confirmed note can be cancelled; this note is {note.status} ({hint})",
        )

    deliveries = session.scalars(
        select(StockLedgerEntry)
        .where(
            StockLedgerEntry.delivery_note_line_id.in_([line.id for line in note.lines]),
            StockLedgerEntry.entry_type == EntryType.DELIVERY,
        )
        .order_by(StockLedgerEntry.item_id)
    ).all()
    stock.lock_balances(session, [entry.item_id for entry in deliveries])
    today = business_today()
    for delivery in deliveries:
        stock.record_delivery_reversal(
            session, delivery, today, note=f"Delivery note {note.number} cancelled"
        )

    note.status = DeliveryNoteStatus.CANCELLED
    note.cancelled_at = func.now()
    note.cancellation_reason = reason
    session.flush()
    session.refresh(note)
    return note


def line_costs(session: Session, note: DeliveryNote) -> dict[int, Decimal]:
    """What each line's stock cost when it was delivered (from the ledger), by line id."""
    rows = session.execute(
        select(StockLedgerEntry.delivery_note_line_id, StockLedgerEntry.value).where(
            StockLedgerEntry.delivery_note_line_id.in_([line.id for line in note.lines]),
            StockLedgerEntry.entry_type == EntryType.DELIVERY,
        )
    )
    return {line_id: -value for line_id, value in rows}


def line_total(line: DeliveryNoteLine) -> Decimal:
    return line.quantity * line.unit_price


def note_total(note: DeliveryNote) -> Decimal:
    return sum((line_total(line) for line in note.lines), Decimal("0"))


@dataclass(frozen=True)
class CustomerTotals:
    delivery_notes: int
    sales: Decimal  # exact, not rounded
    cost: Decimal
    last_delivery_date: date | None


def customer_totals(session: Session, customer_id: int) -> CustomerTotals:
    """What a customer has received, over their confirmed notes.

    Cancelled notes don't count (their stock came back), nor do drafts. The
    cost is what the stock cost when each note was confirmed, as recorded on
    the ledger, so later purchases at other prices don't change it.
    """
    confirmed = (
        DeliveryNote.customer_id == customer_id,
        DeliveryNote.status == DeliveryNoteStatus.CONFIRMED,
    )
    count, last_date = session.execute(
        select(func.count(), func.max(DeliveryNote.delivery_date)).where(*confirmed)
    ).one()
    sales = session.scalar(
        select(func.sum(DeliveryNoteLine.quantity * DeliveryNoteLine.unit_price))
        .join(DeliveryNote, DeliveryNoteLine.delivery_note_id == DeliveryNote.id)
        .where(*confirmed)
    )
    # Delivery entries take stock out, so their values are negative.
    delivered_value = session.scalar(
        select(func.sum(StockLedgerEntry.value))
        .join(DeliveryNoteLine, StockLedgerEntry.delivery_note_line_id == DeliveryNoteLine.id)
        .join(DeliveryNote, DeliveryNoteLine.delivery_note_id == DeliveryNote.id)
        .where(*confirmed, StockLedgerEntry.entry_type == EntryType.DELIVERY)
    )
    return CustomerTotals(
        delivery_notes=count,
        sales=sales or Decimal("0"),
        cost=-(delivered_value or Decimal("0")),
        last_delivery_date=last_date,
    )


def _lock_note(session: Session, note_id: int) -> DeliveryNote:
    """Lock the note row: a second confirmation of the same note waits here, then
    finds it already confirmed."""
    note = session.scalars(
        select(DeliveryNote)
        .where(DeliveryNote.id == note_id)
        .with_for_update(of=DeliveryNote)
        .execution_options(populate_existing=True)
    ).one_or_none()
    if note is None:
        raise AppError(
            status.HTTP_404_NOT_FOUND, "delivery_note_not_found", "Delivery note not found"
        )
    return note


def _next_number(session: Session) -> int:
    """Take the next delivery note number from the locked counter row.

    The lock is held until the transaction ends, so confirmations get their
    numbers one at a time; a rollback undoes the increment, so no gaps.
    """
    counter = session.scalars(
        select(DocumentCounter)
        .where(DocumentCounter.name == DELIVERY_NOTE_COUNTER)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    number = counter.next_value
    counter.next_value += 1
    return number


def _require_draft(note: DeliveryNote, action: str) -> None:
    if note.status != DeliveryNoteStatus.DRAFT:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "delivery_note_not_draft",
            f"Only a draft can be {'edited' if action == 'edit' else 'deleted'}; this note is "
            f"{note.status}",
        )


def _resolve_customer(session: Session, ref: CustomerRef, actor_id: int | None) -> Customer:
    if ref.id is not None:
        customer = session.get(Customer, ref.id)
        if customer is None:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "customer_not_found", "Customer not found"
            )
        if not customer.is_active:
            raise AppError(
                status.HTTP_409_CONFLICT, "customer_inactive", "This customer is inactive"
            )
        return customer

    # A typed name: use the active customer with that name (ignoring case and
    # surrounding spaces), or create one. Two or more matches: ask, don't guess.
    name = (ref.name or "").strip()
    matches = session.scalars(
        select(Customer).where(
            Customer.is_active, func.lower(func.trim(Customer.name)) == name.lower()
        )
    ).all()
    if len(matches) > 1:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "customer_ambiguous",
            f"{len(matches)} customers are named {name!r}; pick one from the list",
        )
    if matches:
        return matches[0]
    customer = Customer(name=name)
    session.add(customer)
    session.flush()
    session.refresh(customer)  # the code comes from the database
    audit.record(
        session,
        actor_id,
        "customer.created",
        "customer",
        customer.id,
        after=audit.snapshot(customer),
    )
    return customer


def _build_lines(session: Session, lines: list[LineInput]) -> list[DeliveryNoteLine]:
    """Turn input lines into rows numbered 1..n in the order given."""
    built = []
    for line_no, line in enumerate(lines, start=1):
        item = session.get(Item, line.item_id)
        if item is None:
            raise AppError(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "item_not_found", "Item not found"
            )
        if not item.is_active:
            raise AppError(
                status.HTTP_409_CONFLICT, "item_inactive", f"Item {item.code} is inactive"
            )
        built.append(
            DeliveryNoteLine(
                line_no=line_no, item=item, quantity=line.quantity, unit_price=line.unit_price
            )
        )
    return built
