from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.units import UnitRead

# strict: must be a JSON number. Lax mode would turn true into 1 and "7" into 7.
ItemCode = Annotated[int, Field(gt=0, strict=True)]
ItemName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# Matches the NUMERIC(14, 3) column, so bad input is a 422 instead of a database error.
StockLevel = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=3)]


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: ItemCode
    name_ar: ItemName
    name_en: ItemName
    unit_id: int
    min_stock_level: StockLevel = Decimal("0")


class ItemUpdate(BaseModel):
    """Partial update: only the fields sent are changed.

    The defaults are None, but the types don't allow None, so sending
    `"name_ar": null` is rejected. `code` is deliberately not editable.
    """

    model_config = ConfigDict(extra="forbid")

    name_ar: ItemName = None
    name_en: ItemName = None
    unit_id: int = None
    min_stock_level: StockLevel = None


class ItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: int
    name_ar: str
    name_en: str
    unit: UnitRead
    min_stock_level: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ItemWithStockRead(ItemRead):
    """An item plus its current stock."""

    stock_quantity: Decimal
    stock_value: Decimal  # SAR, rounded to 2 decimal places
    average_cost: Decimal | None  # SAR per unit, 4 decimal places; None when there is no stock
    is_low_stock: bool  # stock is below min_stock_level
