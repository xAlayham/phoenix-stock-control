from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, status

from app.api.deps import SessionDep
from app.models import StockLedgerEntry
from app.schemas.stock import AdjustmentCreate, InboundStockCreate, StockEntryRead, StockRead
from app.services import stock

router = APIRouter(prefix="/items/{item_id}", tags=["stock"])

SAR = Decimal("0.01")


@router.post("/opening-stock", response_model=StockEntryRead, status_code=status.HTTP_201_CREATED)
def record_opening_stock(
    item_id: int, payload: InboundStockCreate, session: SessionDep
) -> StockLedgerEntry:
    entry = stock.record_opening_stock(session, item_id, **payload.model_dump())
    session.commit()
    return entry


@router.post("/receipts", response_model=StockEntryRead, status_code=status.HTTP_201_CREATED)
def record_receipt(
    item_id: int, payload: InboundStockCreate, session: SessionDep
) -> StockLedgerEntry:
    entry = stock.record_receipt(session, item_id, **payload.model_dump())
    session.commit()
    return entry


@router.post("/adjustments", response_model=StockEntryRead, status_code=status.HTTP_201_CREATED)
def record_adjustment(
    item_id: int, payload: AdjustmentCreate, session: SessionDep
) -> StockLedgerEntry:
    entry = stock.record_adjustment(session, item_id, **payload.model_dump())
    session.commit()
    return entry


@router.get("/stock", response_model=StockRead)
def get_stock(item_id: int, session: SessionDep) -> StockRead:
    """Current stock, also for inactive items. Zero if nothing has moved yet."""
    stock.get_item_or_404(session, item_id)
    balance = stock.get_balance(session, item_id)
    if balance is None:
        return StockRead(
            item_id=item_id, quantity=Decimal("0"), total_value=Decimal("0"), average_cost=None
        )
    return StockRead(
        item_id=item_id,
        quantity=balance.quantity,
        total_value=balance.total_value.quantize(SAR, ROUND_HALF_UP),
        average_cost=stock.average_cost(balance),
    )
