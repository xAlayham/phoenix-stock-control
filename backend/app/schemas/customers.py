from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    StringConstraints,
)

# Saudi users often type phone numbers with Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩).
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _blank_to_none(value: Any) -> Any:
    """An empty or whitespace-only optional field means "not given"."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _normalise_phone(phone: str) -> str:
    return phone.translate(_ARABIC_DIGITS)


CustomerName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Address = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None,
    BeforeValidator(_blank_to_none),
]
ContactPerson = Annotated[
    Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None,
    BeforeValidator(_blank_to_none),
]
# Digits, spaces, + - ( ), e.g. "+966 50 123 4567" or "013-864-1234".
Phone = Annotated[
    Annotated[
        str,
        StringConstraints(strip_whitespace=True),
        AfterValidator(_normalise_phone),
        StringConstraints(pattern=r"^[0-9+()\- ]{5,32}$"),
    ]
    | None,
    BeforeValidator(_blank_to_none),
]
Email = Annotated[EmailStr | None, BeforeValidator(_blank_to_none)]


class CustomerCreate(BaseModel):
    """Only the name is required. The code is assigned automatically."""

    model_config = ConfigDict(extra="forbid")

    name: CustomerName
    address: Address = None
    contact_person: ContactPerson = None
    phone: Phone = None
    email: Email = None


class CustomerUpdate(BaseModel):
    """Partial update: only the fields sent are changed.

    `name` can't be null (its type doesn't allow None). The other fields can be
    sent as null or "" to clear them. `code` is not editable.
    """

    model_config = ConfigDict(extra="forbid")

    name: CustomerName = None
    address: Address = None
    contact_person: ContactPerson = None
    phone: Phone = None
    email: Email = None


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: int
    name: str
    address: str | None
    contact_person: str | None
    phone: str | None
    email: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LastPriceRead(BaseModel):
    """The price this customer last paid for an item, on a confirmed delivery note.

    All fields after item_id are None when the customer never bought the item.
    """

    item_id: int
    unit_price: Decimal | None
    delivery_note_id: int | None
    delivery_note_number: int | None
    delivery_date: date | None


class CustomerTotalsRead(BaseModel):
    """Over the customer's confirmed delivery notes (not drafts or cancelled ones)."""

    delivery_notes: int
    sales: Decimal  # SAR, rounded to 2 decimal places
    cost: Decimal  # what the delivered stock cost (average cost when confirmed)
    profit: Decimal
    last_delivery_date: date | None
