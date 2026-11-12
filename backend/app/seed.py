"""Fill the dev database with realistic sample data.

    python -m app.seed            # only into an empty database
    python -m app.seed --reset    # wipe items, stock, customers, delivery notes and users first

Also creates the admin user DEV_USERNAME with password DEV_PASSWORD, if missing.

Item names are the client's real product list; every quantity, cost and
customer is invented. Stock goes through the real stock service, so the sample
data obeys the same rules as real use (locking, weighted average, the ledger).
"""

import argparse
import sys
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import exists, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import Customer, Item, Unit, User
from app.permissions import ADMIN_ROLE
from app.services import auth, stock

# (code, Arabic name, English name, minimum stock in kg, opening kg, opening cost per kg)
ITEMS = [
    (1, "فول", "Fava beans", 200, 850, "5.20"),
    (2, "حبة البركة", "Black seed", 50, 120, "18.50"),
    (3, "يانسون", "Anise", 40, 35, "15.75"),  # starts below its minimum
    (4, "كزبرة سمرة", "Coriander, brown", 60, 300, "7.40"),
    (5, "كزبرة كسر", "Coriander, crushed", 60, 180, "8.10"),
    (6, "كزبرة خضرة", "Coriander, green", 60, 90, "9.00"),
    (7, "كمون أسمر", "Cumin, brown", 80, 400, "14.25"),
    (8, "كمون أخضر", "Cumin, green", 80, 260, "16.00"),
    (9, "فريكة", "Freekeh", 50, 140, "12.30"),
    (10, "حمص خشن", "Chickpeas, coarse", 150, 700, "6.80"),
    (11, "حمص بلدي", "Chickpeas, local", 150, 520, "7.10"),
    (12, "عدس مجروش", "Lentils, crushed", 120, 610, "4.90"),
]

# (item code, days ago, kg, cost per kg) - later purchases at different prices
RECEIPTS = [
    (1, 40, 500, "5.60"),
    (7, 35, 200, "15.10"),
    (10, 30, 300, "7.20"),
    (2, 21, 60, "19.00"),
    (12, 14, 400, "5.05"),
    (1, 7, 250, "5.45"),
]

# (item code, days ago, kg, reason) - negative: stock lost
ADJUSTMENTS = [
    (12, 20, -15, "Torn sack"),
    (6, 12, -45, "Spoiled: moisture"),  # takes green coriander below its minimum
    (4, 5, 8, "Stock count: found an extra sack"),
    (9, 3, "-2.350", "Weighing difference after count"),
]

CUSTOMERS = [
    {
        "name": "مؤسسة الواحة للتموين",
        "address": "طريق الملك فهد، الخبر",
        "contact_person": "أبو خالد",
        "phone": "0501112233",
    },
    {
        "name": "Al Noor Trading",
        "address": "Prince Turki St, Al Khobar",
        "contact_person": "Ahmed",
        "phone": "+966 55 444 7788",
        "email": "orders@alnoor.example",
    },
    {"name": "سوبرماركت الخليج", "address": "حي العقربية، الخبر", "phone": "013-864-1234"},
    {"name": "مطعم بيت الفلافل", "contact_person": "سامي", "phone": "0543219876"},
    {"name": "Eastern Catering Co.", "address": "Industrial Area, Dammam"},
]
INACTIVE_CUSTOMER = {"name": "متجر الأمانة (مغلق)", "phone": "0509990000"}

OPENING_DAYS_AGO = 60

# For development only: the seed script refuses to run in production.
DEV_USERNAME = "admin"
DEV_PASSWORD = "phoenix-dev-password"


class SeedError(Exception):
    pass


def check_can_seed(session: Session, reset: bool) -> None:
    if settings.environment == "production":
        raise SeedError("Refusing to seed a production database.")
    if not reset and session.scalar(select(exists().select_from(Item))):
        raise SeedError("The database already has items. Use --reset to wipe them first.")


def wipe(session: Session) -> None:
    """Delete all items, stock, customers, delivery notes and users, and restart numbering.
    Units stay: they come from a migration.

    TRUNCATE skips the ledger's append-only trigger, which only guards row-by-row
    UPDATE and DELETE. That is acceptable for a dev tool, and never used in production.
    """
    session.execute(
        text(
            "TRUNCATE stock_ledger_entries, item_balances, delivery_note_lines, delivery_notes,"
            " items, customers, audit_log, login_sessions, users RESTART IDENTITY"
        )
    )
    session.execute(text("ALTER SEQUENCE customer_code_seq RESTART"))
    session.execute(text("UPDATE document_counters SET next_value = 1"))


def seed(session: Session) -> None:
    """Insert the sample data. Flushes but doesn't commit."""
    today = stock.business_today()
    kg = session.scalars(select(Unit).where(Unit.code == "KG")).one()

    item_ids = {}
    for code, name_ar, name_en, minimum, *_ in ITEMS:
        item = Item(
            code=code,
            name_ar=name_ar,
            name_en=name_en,
            unit_id=kg.id,
            min_stock_level=Decimal(minimum),
        )
        session.add(item)
        session.flush()
        item_ids[code] = item.id

    # In date order: costs are applied in the order movements are recorded.
    for code, *_, quantity, cost in ITEMS:
        stock.record_opening_stock(
            session,
            item_ids[code],
            Decimal(quantity),
            Decimal(cost),
            occurred_on=today - timedelta(days=OPENING_DAYS_AGO),
            note="Opening stock",
        )
    receipts = [(days, "receipt", code, qty, cost) for code, days, qty, cost in RECEIPTS]
    adjustments = [(days, "adjustment", code, qty, why) for code, days, qty, why in ADJUSTMENTS]
    # Oldest first (most days ago), so costs are applied in date order.
    oldest_first = sorted(receipts + adjustments, key=lambda movement: -movement[0])
    for days, kind, code, quantity, extra in oldest_first:
        occurred_on = today - timedelta(days=days)
        if kind == "receipt":
            stock.record_receipt(
                session, item_ids[code], Decimal(quantity), Decimal(extra), occurred_on=occurred_on
            )
        else:
            stock.record_adjustment(
                session, item_ids[code], Decimal(quantity), note=extra, occurred_on=occurred_on
            )

    for fields in CUSTOMERS:
        session.add(Customer(**fields))
    session.add(Customer(**INACTIVE_CUSTOMER, is_active=False))
    session.flush()

    if session.scalar(select(User.id).where(User.username == DEV_USERNAME)) is None:
        auth.create_user(session, DEV_USERNAME, "Admin (dev)", DEV_PASSWORD, ADMIN_ROLE)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fill the dev database with sample data.")
    parser.add_argument(
        "--reset", action="store_true", help="wipe items, stock, customers and users first"
    )
    args = parser.parse_args(argv)

    with SessionLocal() as session:
        try:
            check_can_seed(session, args.reset)
        except SeedError as exc:
            print(exc, file=sys.stderr)
            return 1
        if args.reset:
            wipe(session)
        seed(session)
        session.commit()
    print(f"Seeded {len(ITEMS)} items and {len(CUSTOMERS) + 1} customers.")
    print(f"Log in as {DEV_USERNAME!r} with password {DEV_PASSWORD!r}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
