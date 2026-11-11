from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.models import MAX_LINES
from app.schemas.customers import Address, CustomerName
from app.schemas.stock import Quantity, Reason
from app.schemas.units import UnitRead

PoNumber = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
UnitPrice = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]


class LineCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: int
    quantity: Quantity
    unit_price: UnitPrice  # SAR per unit, agreed with this customer


def _no_repeated_items(lines: list[LineCreate] | None) -> list[LineCreate] | None:
    if lines is not None:
        item_ids = [line.item_id for line in lines]
        if len(item_ids) != len(set(item_ids)):
            raise ValueError("Each item can appear only once on a delivery note")
    return lines


Lines = Annotated[list[LineCreate], Field(max_length=MAX_LINES)]


class DeliveryNoteCreate(BaseModel):
    """A new draft. Give the customer either as `customer_id` or as a typed
    `customer_name` (the existing customer with that name is used, or a new
    one is created). `delivery_date` defaults to today (Riyadh);
    `delivery_location` defaults to the customer's address."""

    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = None
    customer_name: CustomerName | None = None
    po_number: PoNumber
    delivery_date: date | None = None
    delivery_location: Address = None
    lines: Lines = []

    _check_lines = field_validator("lines")(_no_repeated_items)


class DeliveryNoteUpdate(BaseModel):
    """Partial update of a draft. `lines`, when sent, replaces all lines.
    Send `delivery_location: null` (or "") to clear it."""

    model_config = ConfigDict(extra="forbid")

    customer_id: int | None = None
    customer_name: CustomerName | None = None
    po_number: PoNumber = None
    delivery_date: date = None
    delivery_location: Address = None
    lines: Lines | None = None

    _check_lines = field_validator("lines")(_no_repeated_items)


class CancelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Reason  # why it was cancelled, e.g. "customer refused the goods"


class ItemSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: int
    name_ar: str
    name_en: str
    unit: UnitRead


class CustomerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: int
    name: str


class DeliveryNoteLineRead(BaseModel):
    line_no: int
    item: ItemSummary
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal  # SAR, rounded to 2 decimal places
    # Once confirmed: what the stock cost (average cost at that moment) and the
    # profit on this line. None for drafts.
    cost: Decimal | None
    profit: Decimal | None


class DeliveryNoteRead(BaseModel):
    id: int
    number: int | None  # assigned when confirmed
    status: str
    customer: CustomerSummary
    # The name to print: as it was when confirmed, or the current name for a draft.
    customer_name: str
    confirmed_at: datetime | None
    cancelled_at: datetime | None
    cancellation_reason: str | None
    po_number: str
    delivery_date: date
    delivery_location: str | None
    lines: list[DeliveryNoteLineRead]
    total: Decimal  # SAR, rounded to 2 decimal places
    total_cost: Decimal | None  # None for drafts
    profit: Decimal | None  # None for drafts
    created_at: datetime
    updated_at: datetime


class DeliveryNoteSummary(BaseModel):
    id: int
    number: int | None
    status: str
    customer: CustomerSummary
    customer_name: str
    po_number: str
    delivery_date: date
    line_count: int
    total: Decimal


class DeliveryNotePage(BaseModel):
    items: list[DeliveryNoteSummary]
    next_before_id: int | None  # pass as before_id for the next (older) page; None at the end
