from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep, require
from app.models import AuditEntry
from app.permissions import PermissionCode
from app.schemas.audit import AuditEntryRead, AuditPage

router = APIRouter(
    prefix="/audit-log",
    tags=["activity log"],
    dependencies=[require(PermissionCode.AUDIT_LOG_VIEW)],
)


@router.get("", response_model=AuditPage)
def list_audit_log(
    session: SessionDep,
    actor_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    action: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    before_id: int | None = None,
) -> AuditPage:
    """Newest first. Filter by who, by record (e.g. entity_type=item&entity_id=3),
    or by action; page with `before_id`."""
    stmt = (
        select(AuditEntry)
        .options(selectinload(AuditEntry.actor))
        .order_by(AuditEntry.id.desc())
        .limit(limit + 1)
    )
    if actor_id is not None:
        stmt = stmt.where(AuditEntry.actor_id == actor_id)
    if entity_type is not None:
        stmt = stmt.where(AuditEntry.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditEntry.entity_id == entity_id)
    if action is not None:
        stmt = stmt.where(AuditEntry.action == action)
    if before_id is not None:
        stmt = stmt.where(AuditEntry.id < before_id)
    entries = list(session.scalars(stmt))
    page = entries[:limit]
    return AuditPage(
        items=[AuditEntryRead.model_validate(entry) for entry in page],
        next_before_id=page[-1].id if len(entries) > limit else None,
    )
