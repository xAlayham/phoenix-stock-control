from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

# Match the NUMERIC(14, 3) and NUMERIC(14, 4) columns.
Quantity = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=3)]
SignedQuantity = Annotated[Decimal, Field(max_digits=14, decimal_places=3)]
UnitCost = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class InboundStockCreate(BaseModel):
    """Opening stock or a receipt. `occurred_on` defaults to today (Riyadh time)."""

    model_config = ConfigDict(extra="forbid")

    quantity: Quantity
    unit_cost: UnitCost
    occurred_on: date | None = None
    note: Note | None = None


class AdjustmentCreate(BaseModel):
    """A correction. Positive quantity: stock found. Negative: stock lost or damaged.

    `note` (the reason) is required. `unit_cost` is only allowed for stock coming
    in; stock going out always leaves at the average cost.
    """

    model_config = ConfigDict(extra="forbid")

    quantity: SignedQuantity
    unit_cost: UnitCost | None = None
    occurred_on: date | None = None
    note: Reason

    @field_validator("quantity")
    @classmethod
    def not_zero(cls, quantity: Decimal) -> Decimal:
        if quantity == 0:
            raise ValueError("An adjustment can't be zero")
        return quantity

    @field_validator("unit_cost")
    @classmethod
    def only_for_stock_in(cls, unit_cost: Decimal | None, info: ValidationInfo) -> Decimal | None:
        quantity = info.data.get("quantity")  # missing if quantity itself was invalid
        if unit_cost is not None and quantity is not None and quantity < 0:
            raise ValueError("Stock going out always uses the average cost")
        return unit_cost


class StockEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    entry_type: str
    quantity: Decimal
    unit_cost: Decimal
    value: Decimal
    occurred_on: date
    recorded_at: datetime
    note: str | None


class StockRead(BaseModel):
    item_id: int
    quantity: Decimal
    total_value: Decimal  # SAR, rounded to 2 decimal places
    average_cost: Decimal | None  # SAR per unit, 4 decimal places; None when there is no stock


class MovementRead(StockEntryRead):
    """A movement and the item's balance just after it."""

    balance_quantity: Decimal
    balance_value: Decimal  # SAR, rounded to 2 decimal places
    balance_average_cost: Decimal | None


class MovementPage(BaseModel):
    items: list[MovementRead]
    next_before_id: int | None  # pass as before_id to get the next (older) page; None at the end
