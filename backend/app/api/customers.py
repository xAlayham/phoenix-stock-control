from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter, Query, status
from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUserDep, SessionDep, require
from app.errors import AppError
from app.models import Customer, DeliveryNote, DeliveryNoteLine, DeliveryNoteStatus
from app.permissions import PermissionCode
from app.schemas.customers import (
    CustomerCreate,
    CustomerRead,
    CustomerTotalsRead,
    CustomerUpdate,
    LastPriceRead,
)
from app.services import audit
from app.services import delivery_notes as notes

router = APIRouter(prefix="/customers", tags=["customers"])


def _get_customer_or_404(session: Session, customer_id: int) -> Customer:
    customer = session.get(Customer, customer_id)
    if customer is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "customer_not_found", "Customer not found")
    return customer


@router.get("", response_model=list[CustomerRead])
def list_customers(
    session: SessionDep,
    q: str | None = None,
    include_inactive: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[Customer]:
    """Active customers by name. `q` matches codes that start with it, and name,
    contact person or phone containing it (case-insensitive)."""
    stmt = select(Customer).order_by(Customer.name, Customer.id).limit(limit).offset(offset)
    if not include_inactive:
        stmt = stmt.where(Customer.is_active)
    if q:
        stmt = stmt.where(
            or_(
                cast(Customer.code, String).startswith(q, autoescape=True),
                Customer.name.icontains(q, autoescape=True),
                Customer.contact_person.icontains(q, autoescape=True),
                Customer.phone.icontains(q, autoescape=True),
            )
        )
    return list(session.scalars(stmt))


@router.post(
    "",
    response_model=CustomerRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[require(PermissionCode.CUSTOMERS_MANAGE)],
)
def create_customer(payload: CustomerCreate, session: SessionDep, user: CurrentUserDep) -> Customer:
    customer = Customer(**payload.model_dump())
    session.add(customer)
    session.flush()
    session.refresh(customer)  # the code comes from the database
    audit.record(
        session,
        user.id,
        "customer.created",
        "customer",
        customer.id,
        after=audit.snapshot(customer),
    )
    session.commit()
    return customer


@router.get("/{customer_id}", response_model=CustomerRead)
def get_customer(customer_id: int, session: SessionDep) -> Customer:
    return _get_customer_or_404(session, customer_id)


@router.get("/{customer_id}/totals", response_model=CustomerTotalsRead)
def get_customer_totals(customer_id: int, session: SessionDep) -> CustomerTotalsRead:
    """Deliveries, sales, cost and profit over the customer's confirmed notes."""
    _get_customer_or_404(session, customer_id)
    totals = notes.customer_totals(session, customer_id)

    def sar(value: Decimal) -> Decimal:
        return value.quantize(Decimal("0.01"), ROUND_HALF_UP)

    return CustomerTotalsRead(
        delivery_notes=totals.delivery_notes,
        sales=sar(totals.sales),
        cost=sar(totals.cost),
        # From the exact figures, rounded once, like a note's profit.
        profit=sar(totals.sales - totals.cost),
        last_delivery_date=totals.last_delivery_date,
    )


@router.patch(
    "/{customer_id}",
    response_model=CustomerRead,
    dependencies=[require(PermissionCode.CUSTOMERS_MANAGE)],
)
def update_customer(
    customer_id: int, payload: CustomerUpdate, session: SessionDep, user: CurrentUserDep
) -> Customer:
    customer = _get_customer_or_404(session, customer_id)
    before = audit.snapshot(customer)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    session.flush()
    audit.record_update(
        session,
        user.id,
        "customer.updated",
        "customer",
        customer.id,
        before,
        audit.snapshot(customer),
    )
    session.commit()
    return customer


@router.get("/{customer_id}/last-price", response_model=LastPriceRead)
def get_last_price(customer_id: int, item_id: int, session: SessionDep) -> LastPriceRead:
    """The unit price on this customer's most recent confirmed delivery of the item.

    Used to pre-fill the price on a new delivery note line. Drafts and cancelled
    notes don't count: only prices the customer actually accepted.
    """
    _get_customer_or_404(session, customer_id)
    row = session.execute(
        select(
            DeliveryNoteLine.unit_price,
            DeliveryNote.id,
            DeliveryNote.number,
            DeliveryNote.delivery_date,
        )
        .join(DeliveryNote, DeliveryNoteLine.delivery_note_id == DeliveryNote.id)
        .where(
            DeliveryNote.customer_id == customer_id,
            DeliveryNote.status == DeliveryNoteStatus.CONFIRMED,
            DeliveryNoteLine.item_id == item_id,
        )
        .order_by(DeliveryNote.confirmed_at.desc(), DeliveryNote.id.desc())
        .limit(1)
    ).first()
    if row is None:
        return LastPriceRead(
            item_id=item_id,
            unit_price=None,
            delivery_note_id=None,
            delivery_note_number=None,
            delivery_date=None,
        )
    unit_price, note_id, number, delivery_date = row
    return LastPriceRead(
        item_id=item_id,
        unit_price=unit_price,
        delivery_note_id=note_id,
        delivery_note_number=number,
        delivery_date=delivery_date,
    )


@router.post(
    "/{customer_id}/deactivate",
    response_model=CustomerRead,
    dependencies=[require(PermissionCode.CUSTOMERS_MANAGE)],
)
def deactivate_customer(customer_id: int, session: SessionDep, user: CurrentUserDep) -> Customer:
    return _set_active(session, user.id, _get_customer_or_404(session, customer_id), False)


@router.post(
    "/{customer_id}/activate",
    response_model=CustomerRead,
    dependencies=[require(PermissionCode.CUSTOMERS_MANAGE)],
)
def activate_customer(customer_id: int, session: SessionDep, user: CurrentUserDep) -> Customer:
    return _set_active(session, user.id, _get_customer_or_404(session, customer_id), True)


def _set_active(session: Session, actor_id: int, customer: Customer, active: bool) -> Customer:
    if customer.is_active != active:
        customer.is_active = active
        action = "customer.activated" if active else "customer.deactivated"
        audit.record(session, actor_id, action, "customer", customer.id)
    session.commit()
    return customer
