from fastapi import APIRouter, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUserDep, SessionDep, require
from app.api.errors import AppError, violated_constraint
from app.models import Unit
from app.permissions import PermissionCode
from app.schemas.units import UnitCreate, UnitRead
from app.services import audit

router = APIRouter(prefix="/units", tags=["units"])


@router.get("", response_model=list[UnitRead])
def list_units(session: SessionDep) -> list[Unit]:
    return list(session.scalars(select(Unit).order_by(Unit.code)))


@router.post(
    "",
    response_model=UnitRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[require(PermissionCode.UNITS_MANAGE)],
)
def create_unit(payload: UnitCreate, session: SessionDep, user: CurrentUserDep) -> Unit:
    unit = Unit(**payload.model_dump())
    session.add(unit)
    try:
        session.flush()
        audit.record(session, user.id, "unit.created", "unit", unit.id, after=audit.snapshot(unit))
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if violated_constraint(exc) == "uq_units_code":
            raise AppError(
                status.HTTP_409_CONFLICT, "unit_code_taken", "A unit with this code already exists"
            ) from exc
        raise
    return unit
