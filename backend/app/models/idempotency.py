from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, SmallInteger, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class IdempotencyRecord(Base):
    """A request the client marked with an Idempotency-Key, and the response it got.

    The row is inserted at the start of the request's transaction and filled in
    at the end, so it only ever becomes visible together with the work it
    describes: committed both or neither. A failed request leaves no row, so a
    retry with the same key runs again.
    """

    __tablename__ = "idempotency_records"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    # Fingerprint of what was asked (endpoint + body), to catch a key reused for
    # a different request.
    request_hash: Mapped[str] = mapped_column(String(64))
    response_status: Mapped[int | None] = mapped_column(SmallInteger)
    response_body: Mapped[Any | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
