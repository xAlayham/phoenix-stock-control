from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.user import User


class AuditEntry(Base):
    """One thing someone did: who, what, to which record, and the data before and after.

    Append-only, like the stock ledger: a database trigger refuses UPDATE and
    DELETE. Written in the same transaction as the change it describes, so the
    two are committed together or not at all.
    """

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_entity", "entity_type", "entity_id", "id"),
        Index("ix_audit_log_actor_id", "actor_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # None: done from the command line, the seed script, or by someone not logged in.
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(64))  # e.g. "delivery_note.confirmed"
    entity_type: Mapped[str] = mapped_column(String(40))  # e.g. "delivery_note"
    entity_id: Mapped[int | None]
    # Creating: only `after`. Deleting: only `before`. Editing: only the changed fields.
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    actor: Mapped[User | None] = relationship()
