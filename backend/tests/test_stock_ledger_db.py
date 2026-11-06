"""Rules the database enforces on its own, even if the app is bypassed.

These insert raw SQL on purpose: they prove the backstops work when someone
skips the API, e.g. a bug, a script, or a manual fix in psql.
"""

from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.services.stock import record_receipt


@pytest.fixture
def item_id(create_item):
    return create_item()["id"]


def insert_entry(session, item_id, entry_type, quantity, unit_cost="1", value=None):
    if value is None:
        value = Decimal(quantity) * Decimal(unit_cost)
    session.execute(
        text(
            "INSERT INTO stock_ledger_entries"
            " (item_id, entry_type, quantity, unit_cost, value, occurred_on)"
            " VALUES (:item_id, :entry_type, :quantity, :unit_cost, :value, CURRENT_DATE)"
        ),
        {
            "item_id": item_id,
            "entry_type": entry_type,
            "quantity": quantity,
            "unit_cost": unit_cost,
            "value": value,
        },
    )


def test_ledger_rows_cannot_be_updated(session, item_id):
    entry = record_receipt(session, item_id, 10, 5)

    with pytest.raises(DBAPIError, match="append-only: UPDATE"):
        session.execute(
            text("UPDATE stock_ledger_entries SET quantity = 999 WHERE id = :id"), {"id": entry.id}
        )


def test_ledger_rows_cannot_be_deleted(session, item_id):
    entry = record_receipt(session, item_id, 10, 5)

    with pytest.raises(DBAPIError, match="append-only: DELETE"):
        session.execute(text("DELETE FROM stock_ledger_entries WHERE id = :id"), {"id": entry.id})


@pytest.mark.parametrize(
    ("entry_type", "quantity"),
    [
        ("receipt", -5),  # stock in must be positive
        ("opening", -5),
        ("delivery", 5),  # stock out must be negative
        ("adjustment", 0),
        ("gift", 5),  # not a known type
    ],
)
def test_quantity_sign_must_match_the_type(session, item_id, entry_type, quantity):
    with pytest.raises(IntegrityError):
        insert_entry(session, item_id, entry_type, quantity)


def test_unit_cost_cannot_be_negative(session, item_id):
    with pytest.raises(IntegrityError):
        insert_entry(session, item_id, "receipt", 5, unit_cost="-1")


@pytest.mark.parametrize(("quantity", "value"), [(5, -10), (-5, 10)])
def test_value_sign_must_match_the_quantity(session, item_id, quantity, value):
    with pytest.raises(IntegrityError, match="value_sign_matches_quantity"):
        insert_entry(session, item_id, "adjustment", quantity, value=value)


def test_only_one_opening_entry_per_item(session, item_id):
    insert_entry(session, item_id, "opening", 5)

    with pytest.raises(IntegrityError, match="uq_stock_ledger_entries_one_opening_per_item"):
        insert_entry(session, item_id, "opening", 5)


def test_balance_cannot_go_negative(session, item_id):
    with pytest.raises(IntegrityError, match="ck_item_balances_quantity_non_negative"):
        session.execute(
            text("INSERT INTO item_balances (item_id, quantity) VALUES (:item_id, -1)"),
            {"item_id": item_id},
        )
