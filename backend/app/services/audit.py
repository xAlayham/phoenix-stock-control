"""The activity log: who changed what, with the data before and after."""

from decimal import Decimal
from typing import Any

from fastapi.encoders import jsonable_encoder
from sqlalchemy import inspect
from sqlalchemy.orm import Session, object_session

from app.models import AuditEntry, DeliveryNote

# Bookkeeping columns that change on every edit and add nothing to the history.
_SKIPPED = {"created_at", "updated_at", "password_hash"}


def snapshot(row: Any) -> dict[str, Any]:
    """A database row's columns as stored (10 becomes "10.000"), as JSON-ready
    values: Decimals as strings, dates as ISO text. Writes pending changes first."""
    session = object_session(row)
    if session is not None:
        session.flush()
        session.refresh(row)
    values = {
        column.key: getattr(row, column.key)
        for column in inspect(row).mapper.column_attrs
        if column.key not in _SKIPPED
    }
    return jsonable_encoder(values, custom_encoder={Decimal: str})


def note_snapshot(note: DeliveryNote) -> dict[str, Any]:
    """A delivery note with its lines, as they matter to a reader of the history."""
    data = snapshot(note)
    lines = [snapshot(line) for line in note.lines]
    data["lines"] = [
        {key: line[key] for key in ("item_id", "quantity", "unit_price")} for line in lines
    ]
    return data


def changes(before: dict[str, Any], after: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Only the fields that differ, from both sides."""
    changed = [key for key in after if before.get(key) != after[key]]
    return {key: before.get(key) for key in changed}, {key: after[key] for key in changed}


def record(
    session: Session,
    actor_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """Add an entry to the caller's transaction; it commits (or not) with the change."""
    session.add(
        AuditEntry(
            actor_id=actor_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before=before,
            after=after,
        )
    )


def record_update(
    session: Session,
    actor_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int,
    before: dict[str, Any],
    after: dict[str, Any],
) -> None:
    """Record an edit with only the changed fields; nothing if nothing changed."""
    old, new = changes(before, after)
    if new:
        record(session, actor_id, action, entity_type, entity_id, before=old, after=new)
