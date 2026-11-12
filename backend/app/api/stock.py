from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import JSONResponse

from app.api.deps import CurrentUserDep, SessionDep, require
from app.api.idempotency import IdempotencyKey, fingerprint, run_idempotent
from app.models import StockLedgerEntry
from app.permissions import PermissionCode
from app.schemas.stock import (
    AdjustmentCreate,
    InboundStockCreate,
    MovementPage,
    MovementRead,
    StockEntryRead,
    StockRead,
)
from app.services import audit, stock

router = APIRouter(prefix="/items/{item_id}", tags=["stock"])

SAR = Decimal("0.01")


def _logged(session, actor_id: int, action: str, entry: StockLedgerEntry) -> StockLedgerEntry:
    audit.record(
        session, actor_id, action, "stock_ledger_entry", entry.id, after=audit.snapshot(entry)
    )
    return entry


# Stock movements accept an Idempotency-Key: two identical receipts are both
# valid, so only the key can tell a retry from a genuine second delivery.


@router.post(
    "/opening-stock",
    response_model=StockEntryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[require(PermissionCode.STOCK_RECEIVE)],
)
def record_opening_stock(
    item_id: int,
    payload: InboundStockCreate,
    session: SessionDep,
    user: CurrentUserDep,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    return run_idempotent(
        session,
        idempotency_key,
        fingerprint(f"POST /items/{item_id}/opening-stock", payload, user.id),
        lambda: _logged(
            session,
            user.id,
            "stock.opening_recorded",
            stock.record_opening_stock(session, item_id, **payload.model_dump()),
        ),
        StockEntryRead.model_validate,
        status.HTTP_201_CREATED,
    )


@router.post(
    "/receipts",
    response_model=StockEntryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[require(PermissionCode.STOCK_RECEIVE)],
)
def record_receipt(
    item_id: int,
    payload: InboundStockCreate,
    session: SessionDep,
    user: CurrentUserDep,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    return run_idempotent(
        session,
        idempotency_key,
        fingerprint(f"POST /items/{item_id}/receipts", payload, user.id),
        lambda: _logged(
            session,
            user.id,
            "stock.received",
            stock.record_receipt(session, item_id, **payload.model_dump()),
        ),
        StockEntryRead.model_validate,
        status.HTTP_201_CREATED,
    )


@router.post(
    "/adjustments",
    response_model=StockEntryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[require(PermissionCode.STOCK_ADJUST)],
)
def record_adjustment(
    item_id: int,
    payload: AdjustmentCreate,
    session: SessionDep,
    user: CurrentUserDep,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    return run_idempotent(
        session,
        idempotency_key,
        fingerprint(f"POST /items/{item_id}/adjustments", payload, user.id),
        lambda: _logged(
            session,
            user.id,
            "stock.adjusted",
            stock.record_adjustment(session, item_id, **payload.model_dump()),
        ),
        StockEntryRead.model_validate,
        status.HTTP_201_CREATED,
    )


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


@router.get("/movements", response_model=MovementPage)
def list_movements(
    item_id: int,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    before_id: int | None = None,
) -> MovementPage:
    """Movement history, newest first, each with the balance right after it."""
    page, next_before_id = stock.list_movements(session, item_id, limit, before_id)
    return MovementPage(
        items=[
            MovementRead(
                **StockEntryRead.model_validate(movement.entry).model_dump(),
                balance_quantity=movement.balance_quantity,
                balance_value=movement.balance_value.quantize(SAR, ROUND_HALF_UP),
                balance_average_cost=stock.average_of(
                    movement.balance_quantity, movement.balance_value
                ),
            )
            for movement in page
        ],
        next_before_id=next_before_id,
    )
