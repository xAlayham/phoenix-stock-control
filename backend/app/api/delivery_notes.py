import logging
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserDep, SessionDep, require
from app.api.idempotency import IdempotencyKey, fingerprint, run_idempotent
from app.config import settings
from app.errors import AppError
from app.models import DeliveryNote, DeliveryNoteStatus
from app.pdf import delivery_note as printed
from app.permissions import PermissionCode
from app.schemas.delivery_notes import (
    CancelRequest,
    CustomerSummary,
    DeliveryNoteCreate,
    DeliveryNoteLineRead,
    DeliveryNotePage,
    DeliveryNoteRead,
    DeliveryNoteSummary,
    DeliveryNoteUpdate,
    ItemSummary,
)
from app.services import audit
from app.services import delivery_notes as service

router = APIRouter(prefix="/delivery-notes", tags=["delivery notes"])
logger = logging.getLogger(__name__)

SAR = Decimal("0.01")


def _sar(value: Decimal) -> Decimal:
    return value.quantize(SAR, ROUND_HALF_UP)


def _customer_ref(customer_id: int | None, customer_name: str | None) -> service.CustomerRef:
    if (customer_id is None) == (customer_name is None):
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "customer_required",
            "Give either customer_id or customer_name, not both",
        )
    return service.CustomerRef(id=customer_id, name=customer_name)


def _lines(lines) -> list[service.LineInput]:
    return [service.LineInput(line.item_id, line.quantity, line.unit_price) for line in lines]


def _display_name(note: DeliveryNote) -> str:
    return note.customer_name if note.customer_name is not None else note.customer.name


def _read(session: Session, note: DeliveryNote) -> DeliveryNoteRead:
    is_draft = note.status == DeliveryNoteStatus.DRAFT
    costs = {} if is_draft else service.line_costs(session, note)
    total = service.note_total(note)
    total_cost = None if is_draft else sum(costs.values(), Decimal("0"))
    return DeliveryNoteRead(
        id=note.id,
        number=note.number,
        status=note.status,
        customer=CustomerSummary.model_validate(note.customer),
        customer_name=_display_name(note),
        confirmed_at=note.confirmed_at,
        cancelled_at=note.cancelled_at,
        cancellation_reason=note.cancellation_reason,
        po_number=note.po_number,
        delivery_date=note.delivery_date,
        delivery_location=note.delivery_location,
        lines=[
            DeliveryNoteLineRead(
                line_no=line.line_no,
                item=ItemSummary.model_validate(line.item),
                quantity=line.quantity,
                unit_price=line.unit_price,
                line_total=_sar(service.line_total(line)),
                cost=None if is_draft else _sar(costs[line.id]),
                profit=None if is_draft else _sar(service.line_total(line) - costs[line.id]),
            )
            for line in note.lines
        ],
        total=_sar(total),
        total_cost=None if total_cost is None else _sar(total_cost),
        # Profit from the exact figures, rounded once, like the total.
        profit=None if total_cost is None else _sar(total - total_cost),
        created_at=note.created_at,
        updated_at=note.updated_at,
    )


# What a confirmation or cancellation changed, for the activity log.
_TRANSITION_FIELDS = {
    "confirmed": ("status", "number", "delivery_date", "customer_name"),
    "cancelled": ("status", "cancellation_reason"),
}
_PREVIOUS_STATUS = {"confirmed": "draft", "cancelled": "confirmed"}


def _transitioned(session: Session, actor_id: int, status_: str, note: DeliveryNote):
    after = audit.snapshot(note)
    audit.record(
        session,
        actor_id,
        f"delivery_note.{status_}",
        "delivery_note",
        note.id,
        before={"status": _PREVIOUS_STATUS[status_]},
        after={field: after[field] for field in _TRANSITION_FIELDS[status_]},
    )
    return note


@router.get("", response_model=DeliveryNotePage)
def list_delivery_notes(
    session: SessionDep,
    status_: Annotated[
        Literal["draft", "confirmed", "cancelled"] | None, Query(alias="status")
    ] = None,
    customer_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before_id: int | None = None,
) -> DeliveryNotePage:
    """Newest first. Filter by status, customer and delivery date (`date_from`
    and `date_to` both included); page with `before_id`."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "date_range_invalid",
            "date_from is after date_to",
        )
    stmt = select(DeliveryNote).order_by(DeliveryNote.id.desc()).limit(limit + 1)
    if date_from is not None:
        stmt = stmt.where(DeliveryNote.delivery_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(DeliveryNote.delivery_date <= date_to)
    if status_ is not None:
        stmt = stmt.where(DeliveryNote.status == status_)
    if customer_id is not None:
        stmt = stmt.where(DeliveryNote.customer_id == customer_id)
    if before_id is not None:
        stmt = stmt.where(DeliveryNote.id < before_id)
    notes = list(session.scalars(stmt))
    page = notes[:limit]
    return DeliveryNotePage(
        items=[
            DeliveryNoteSummary(
                id=note.id,
                number=note.number,
                status=note.status,
                customer=CustomerSummary.model_validate(note.customer),
                customer_name=_display_name(note),
                po_number=note.po_number,
                delivery_date=note.delivery_date,
                line_count=len(note.lines),
                total=_sar(service.note_total(note)),
            )
            for note in page
        ],
        next_before_id=page[-1].id if len(notes) > limit else None,
    )


@router.post(
    "",
    response_model=DeliveryNoteRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[require(PermissionCode.DELIVERY_NOTES_EDIT)],
)
def create_delivery_note(
    payload: DeliveryNoteCreate,
    session: SessionDep,
    user: CurrentUserDep,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    """Create a draft. Send an Idempotency-Key so a double submit makes one draft."""

    def create() -> DeliveryNote:
        note = service.create_draft(
            session,
            _customer_ref(payload.customer_id, payload.customer_name),
            po_number=payload.po_number,
            lines=_lines(payload.lines),
            delivery_date=payload.delivery_date,
            delivery_location=payload.delivery_location,
            actor_id=user.id,
        )
        audit.record(
            session,
            user.id,
            "delivery_note.created",
            "delivery_note",
            note.id,
            after=audit.note_snapshot(note),
        )
        return note

    return run_idempotent(
        session,
        idempotency_key,
        fingerprint("POST /delivery-notes", payload, user.id),
        create,
        lambda note: _read(session, note),
        status.HTTP_201_CREATED,
    )


@router.get("/{note_id}", response_model=DeliveryNoteRead)
def get_delivery_note(note_id: int, session: SessionDep) -> DeliveryNoteRead:
    return _read(session, service.get_note_or_404(session, note_id))


@router.get(
    "/{note_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The printed note"}},
)
def print_delivery_note(note_id: int, session: SessionDep) -> Response:
    """The note on the company's template, without prices, ready to print.
    Confirmed and cancelled notes only (a cancelled one is stamped as such)."""
    note = service.get_note_or_404(session, note_id)
    if note.status == DeliveryNoteStatus.DRAFT:
        raise AppError(
            status.HTTP_409_CONFLICT,
            "delivery_note_not_confirmed",
            "Only confirmed notes can be printed",
        )
    try:
        pdf = printed.render(note, settings.delivery_note_template)
    except printed.TemplateError as error:
        # The details (a server path) go to the server's log, not to the browser.
        logger.error("Can't print delivery notes: %s", error)
        raise AppError(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "pdf_template_unavailable",
            "The delivery note template isn't set up on the server",
        ) from error
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            # "inline": the browser shows it (and its print button) instead of downloading.
            "Content-Disposition": f'inline; filename="delivery-note-{note.number}.pdf"',
            # It changes if the note is cancelled; always fetch it fresh.
            "Cache-Control": "no-store",
        },
    )


@router.patch(
    "/{note_id}",
    response_model=DeliveryNoteRead,
    dependencies=[require(PermissionCode.DELIVERY_NOTES_EDIT)],
)
def update_delivery_note(
    note_id: int, payload: DeliveryNoteUpdate, session: SessionDep, user: CurrentUserDep
) -> DeliveryNoteRead:
    note = service.get_note_or_404(session, note_id)
    before = audit.note_snapshot(note)
    sent = payload.model_fields_set
    customer = None
    if "customer_id" in sent or "customer_name" in sent:
        customer = _customer_ref(payload.customer_id, payload.customer_name)
    service.update_draft(
        session,
        note,
        customer=customer,
        po_number=payload.po_number,
        delivery_date=payload.delivery_date,
        delivery_location=payload.delivery_location,
        clear_location="delivery_location" in sent and payload.delivery_location is None,
        lines=_lines(payload.lines) if payload.lines is not None else None,
        actor_id=user.id,
    )
    session.refresh(note)  # the replaced lines, as stored
    audit.record_update(
        session,
        user.id,
        "delivery_note.updated",
        "delivery_note",
        note.id,
        before,
        audit.note_snapshot(note),
    )
    session.commit()
    return _read(session, note)


@router.post(
    "/{note_id}/confirm",
    response_model=DeliveryNoteRead,
    dependencies=[require(PermissionCode.DELIVERY_NOTES_CONFIRM)],
)
def confirm_delivery_note(
    note_id: int, session: SessionDep, user: CurrentUserDep, idempotency_key: IdempotencyKey = None
) -> JSONResponse:
    """Deduct the stock and assign the next number. All or nothing.

    With an Idempotency-Key, a retry gets the original confirmation back
    instead of a "not a draft" error.
    """
    return run_idempotent(
        session,
        idempotency_key,
        fingerprint(f"POST /delivery-notes/{note_id}/confirm", user_id=user.id),
        lambda: _transitioned(session, user.id, "confirmed", service.confirm(session, note_id)),
        lambda note: _read(session, note),
    )


@router.post(
    "/{note_id}/cancel",
    response_model=DeliveryNoteRead,
    dependencies=[require(PermissionCode.DELIVERY_NOTES_CANCEL)],
)
def cancel_delivery_note(
    note_id: int,
    payload: CancelRequest,
    session: SessionDep,
    user: CurrentUserDep,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    """Cancel a confirmed note: its stock comes back at the original cost, and
    its number stays used. Drafts are deleted instead."""
    return run_idempotent(
        session,
        idempotency_key,
        fingerprint(f"POST /delivery-notes/{note_id}/cancel", payload, user.id),
        lambda: _transitioned(
            session, user.id, "cancelled", service.cancel(session, note_id, payload.reason)
        ),
        lambda note: _read(session, note),
    )


@router.delete(
    "/{note_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[require(PermissionCode.DELIVERY_NOTES_EDIT)],
)
def delete_delivery_note(note_id: int, session: SessionDep, user: CurrentUserDep) -> Response:
    note = service.get_note_or_404(session, note_id)
    before = audit.note_snapshot(note)
    service.delete_draft(session, note)
    audit.record(session, user.id, "delivery_note.deleted", "delivery_note", note_id, before=before)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
