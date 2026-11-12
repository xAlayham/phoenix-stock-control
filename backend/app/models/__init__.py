# Import every model module here, so Base.metadata knows all tables.
# Alembic autogenerate (migrations/env.py) imports this package.
from app.models.audit import AuditEntry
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
from app.models.user import LoginSession, Permission, Role, User, role_permissions

__all__ = [
    "AuditEntry",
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
    "LoginSession",
    "Permission",
    "Role",
    "StockLedgerEntry",
    "Unit",
    "User",
    "role_permissions",
]
