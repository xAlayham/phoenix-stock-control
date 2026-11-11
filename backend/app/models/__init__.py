# Import every model module here, so Base.metadata knows all tables.
# Alembic autogenerate (migrations/env.py) imports this package.
from app.models.counter import DELIVERY_NOTE_COUNTER, DocumentCounter
from app.models.customer import Customer
from app.models.delivery_note import (
    MAX_LINES,
    DeliveryNote,
    DeliveryNoteLine,
    DeliveryNoteStatus,
)
from app.models.idempotency import IdempotencyRecord
from app.models.item import Item
from app.models.stock import EntryType, ItemBalance, StockLedgerEntry
from app.models.unit import Unit

__all__ = [
    "DELIVERY_NOTE_COUNTER",
    "MAX_LINES",
    "Customer",
    "DeliveryNote",
    "DeliveryNoteLine",
    "DeliveryNoteStatus",
    "DocumentCounter",
    "EntryType",
    "IdempotencyRecord",
    "Item",
    "ItemBalance",
    "StockLedgerEntry",
    "Unit",
]
