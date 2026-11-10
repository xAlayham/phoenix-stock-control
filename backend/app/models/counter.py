from sqlalchemy import CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

DELIVERY_NOTE_COUNTER = "delivery_note"


class DocumentCounter(Base):
    """The next number to hand out for a kind of document, e.g. delivery notes.

    Not a Postgres SEQUENCE: a sequence never takes a number back, so a rolled
    back confirmation would leave a gap. This row is locked and incremented in
    the confirming transaction, so a rollback undoes the increment too.
    """

    __tablename__ = "document_counters"
    __table_args__ = (CheckConstraint("next_value > 0", name="next_value_positive"),)

    name: Mapped[str] = mapped_column(String(32), primary_key=True)
    next_value: Mapped[int]
