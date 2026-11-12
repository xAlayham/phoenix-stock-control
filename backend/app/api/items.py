from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, status
from sqlalchemy import String, cast, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import SessionDep, require
from app.api.errors import AppError, violated_constraint
from app.models import Item, ItemBalance, Unit
from app.permissions import PermissionCode
from app.schemas.items import ItemCreate, ItemRead, ItemUpdate, ItemWithStockRead
from app.services.stock import average_cost

router = APIRouter(prefix="/items", tags=["items"])

SAR = Decimal("0.01")


def _get_item_or_404(session: Session, item_id: int) -> Item:
    item = session.get(Item, item_id)
    if item is None:
        raise AppError(status.HTTP_404_NOT_FOUND, "item_not_found", "Item not found")
    return item


def _require_unit(session: Session, unit_id: int) -> None:
    if session.get(Unit, unit_id) is None:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "unit_not_found", "Unit does not exist"
        )


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if violated_constraint(exc) == "uq_items_code":
            raise AppError(
                status.HTTP_409_CONFLICT, "item_code_taken", "An item with this code already exists"
            ) from exc
        raise


@router.get("", response_model=list[ItemWithStockRead])
def list_items(
    session: SessionDep, q: str | None = None, include_inactive: bool = False
) -> list[ItemWithStockRead]:
    """Active items by default, each with its current stock.

    `q` matches codes that start with it (so "1" finds 1, 10, 12) and names that
    contain it, case-insensitively.
    """
    # One query for items and their stock. Items that never moved have no
    # balance row yet (outer join gives None), which means zero stock.
    stmt = (
        select(Item, ItemBalance)
        .outerjoin(ItemBalance, ItemBalance.item_id == Item.id)
        .order_by(Item.code)
    )
    if not include_inactive:
        stmt = stmt.where(Item.is_active)
    if q:
        stmt = stmt.where(
            or_(
                cast(Item.code, String).startswith(q, autoescape=True),
                Item.name_ar.icontains(q, autoescape=True),
                Item.name_en.icontains(q, autoescape=True),
            )
        )
    return [_with_stock(item, balance) for item, balance in session.execute(stmt)]


def _with_stock(item: Item, balance: ItemBalance | None) -> ItemWithStockRead:
    quantity = balance.quantity if balance is not None else Decimal("0")
    value = balance.total_value if balance is not None else Decimal("0")
    return ItemWithStockRead(
        **ItemRead.model_validate(item).model_dump(),
        stock_quantity=quantity,
        stock_value=value.quantize(SAR, ROUND_HALF_UP),
        average_cost=average_cost(balance),
        is_low_stock=quantity < item.min_stock_level,
    )


@router.post(
    "",
    response_model=ItemRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[require(PermissionCode.ITEMS_MANAGE)],
)
def create_item(payload: ItemCreate, session: SessionDep) -> Item:
    _require_unit(session, payload.unit_id)
    item = Item(**payload.model_dump())
    session.add(item)
    _commit(session)
    return item


@router.get("/{item_id}", response_model=ItemWithStockRead)
def get_item(item_id: int, session: SessionDep) -> ItemWithStockRead:
    item = _get_item_or_404(session, item_id)
    return _with_stock(item, session.get(ItemBalance, item_id))


@router.patch(
    "/{item_id}", response_model=ItemRead, dependencies=[require(PermissionCode.ITEMS_MANAGE)]
)
def update_item(item_id: int, payload: ItemUpdate, session: SessionDep) -> Item:
    item = _get_item_or_404(session, item_id)
    changes = payload.model_dump(exclude_unset=True)
    if "unit_id" in changes:
        _require_unit(session, changes["unit_id"])
    for field, value in changes.items():
        setattr(item, field, value)
    _commit(session)
    return item


@router.post(
    "/{item_id}/deactivate",
    response_model=ItemRead,
    dependencies=[require(PermissionCode.ITEMS_MANAGE)],
)
def deactivate_item(item_id: int, session: SessionDep) -> Item:
    item = _get_item_or_404(session, item_id)
    item.is_active = False
    _commit(session)
    return item


@router.post(
    "/{item_id}/activate",
    response_model=ItemRead,
    dependencies=[require(PermissionCode.ITEMS_MANAGE)],
)
def activate_item(item_id: int, session: SessionDep) -> Item:
    item = _get_item_or_404(session, item_id)
    item.is_active = True
    _commit(session)
    return item
