from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# Match the NUMERIC(14, 3) and NUMERIC(14, 4) columns.
Quantity = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=3)]
UnitCost = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class InboundStockCreate(BaseModel):
    """Opening stock or a receipt. `occurred_on` defaults to today (Riyadh time)."""

    model_config = ConfigDict(extra="forbid")

    quantity: Quantity
    unit_cost: UnitCost
    occurred_on: date | None = None
    note: Note | None = None


class StockEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    entry_type: str
    quantity: Decimal
    unit_cost: Decimal
    occurred_on: date
    recorded_at: datetime
    note: str | None


class StockRead(BaseModel):
    item_id: int
    quantity: Decimal
    total_value: Decimal  # SAR, rounded to 2 decimal places
    average_cost: Decimal | None  # SAR per unit, 4 decimal places; None when there is no stock
