"""Delivery notes: drafts now; confirming and cancelling come in 5b and 5d.

The state machine lives here. A note moves only along these transitions:

    draft --confirm--> confirmed --cancel--> cancelled

Drafts can be edited and deleted. Anything else is refused with a coded error,
so no endpoint can quietly change a confirmed note.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import Customer, DeliveryNote, DeliveryNoteLine, DeliveryNoteStatus, Item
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
) -> DeliveryNote:
    resolved = _resolve_customer(session, customer)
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
) -> DeliveryNote:
    """Change a draft. Only the arguments given change; `lines` replaces all lines."""
    _require_draft(note, "edit")
    if customer is not None:
        note.customer = _resolve_customer(session, customer)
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


def line_total(line: DeliveryNoteLine) -> Decimal:
    return line.quantity * line.unit_price


def note_total(note: DeliveryNote) -> Decimal:
    return sum((line_total(line) for line in note.lines), Decimal("0"))


def _require_draft(note: DeliveryNote, action: str) -> None:
    if note.status != DeliveryNoteStatus.DRAFT:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "delivery_note_not_draft",
            f"Only a draft can be {'edited' if action == 'edit' else 'deleted'}; this note is "
            f"{note.status}",
        )


def _resolve_customer(session: Session, ref: CustomerRef) -> Customer:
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
