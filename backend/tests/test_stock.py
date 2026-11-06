from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.models import ItemBalance, StockLedgerEntry
from app.services.stock import business_today


@pytest.fixture
def item(create_item):
    return create_item()


def opening(client, item_id, quantity, unit_cost, **extra):
    return client.post(
        f"/items/{item_id}/opening-stock",
        json={"quantity": quantity, "unit_cost": unit_cost} | extra,
    )


def receive(client, item_id, quantity, unit_cost, **extra):
    return client.post(
        f"/items/{item_id}/receipts", json={"quantity": quantity, "unit_cost": unit_cost} | extra
    )


def stock_of(client, item_id):
    response = client.get(f"/items/{item_id}/stock")
    assert response.status_code == 200, response.text
    body = response.json()
    return {
        "quantity": Decimal(body["quantity"]),
        "total_value": Decimal(body["total_value"]),
        "average_cost": None if body["average_cost"] is None else Decimal(body["average_cost"]),
    }


# Reading stock


def test_new_item_has_no_stock(client, item):
    assert stock_of(client, item["id"]) == {
        "quantity": 0,
        "total_value": 0,
        "average_cost": None,
    }


def test_stock_of_missing_item_is_404(client):
    response = client.get("/items/999999/stock")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "item_not_found"


# Opening stock


def test_opening_stock_sets_the_balance(client, item):
    response = opening(client, item["id"], "100", "4.00")

    assert response.status_code == 201
    entry = response.json()
    assert entry["entry_type"] == "opening"
    assert Decimal(entry["quantity"]) == 100
    assert Decimal(entry["unit_cost"]) == 4
    assert stock_of(client, item["id"]) == {
        "quantity": 100,
        "total_value": 400,
        "average_cost": 4,
    }


def test_opening_stock_is_allowed_only_once(client, item):
    opening(client, item["id"], "100", "4.00")

    response = opening(client, item["id"], "50", "4.00")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "opening_stock_not_allowed"


def test_opening_stock_is_not_allowed_after_a_receipt(client, item):
    receive(client, item["id"], "10", "5.00")

    response = opening(client, item["id"], "100", "4.00")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "opening_stock_not_allowed"


# Receipts and weighted average cost


def test_receipts_update_the_weighted_average_cost(client, item):
    """The chickpea example from docs/design/ledger.md."""
    opening(client, item["id"], "100", "4.00")

    receive(client, item["id"], "300", "5.00")
    assert stock_of(client, item["id"]) == {
        "quantity": 400,
        "total_value": 1900,
        "average_cost": Decimal("4.75"),
    }

    receive(client, item["id"], "50", "6.00")
    assert stock_of(client, item["id"]) == {
        "quantity": 450,
        "total_value": 2200,
        "average_cost": Decimal("4.8889"),  # 2200 / 450, rounded to 4 places
    }


def test_receipt_without_opening_stock(client, item):
    response = receive(client, item["id"], "12.5", "3.20")

    assert response.status_code == 201
    assert response.json()["entry_type"] == "receipt"
    assert stock_of(client, item["id"]) == {
        "quantity": Decimal("12.5"),
        "total_value": 40,
        "average_cost": Decimal("3.2"),
    }


def test_free_stock_lowers_the_average(client, item):
    receive(client, item["id"], "10", "6.00")

    response = receive(client, item["id"], "10", "0")

    assert response.status_code == 201
    assert stock_of(client, item["id"])["average_cost"] == 3


def test_stored_value_is_exactly_the_sum_of_the_ledger(client, session, item):
    """total_value is never rounded, so the cached balance can always be checked."""
    for quantity, unit_cost in [("12.345", "3.3333"), ("0.001", "9999.9999"), ("7", "0.0001")]:
        assert receive(client, item["id"], quantity, unit_cost).status_code == 201

    balance = session.get(ItemBalance, item["id"])
    ledger_quantity, ledger_value = session.execute(
        select(
            func.sum(StockLedgerEntry.quantity),
            func.sum(StockLedgerEntry.quantity * StockLedgerEntry.unit_cost),
        ).where(StockLedgerEntry.item_id == item["id"])
    ).one()
    assert balance.quantity == ledger_quantity
    assert balance.total_value == ledger_value


# Validation


@pytest.mark.parametrize("path", ["opening-stock", "receipts"])
@pytest.mark.parametrize(
    ("bad_fields", "field"),
    [
        ({"quantity": "0"}, "quantity"),
        ({"quantity": "-5"}, "quantity"),
        ({"quantity": "1.2345"}, "quantity"),  # more than 3 decimal places
        ({"unit_cost": "-1"}, "unit_cost"),
        ({"unit_cost": "1.23456"}, "unit_cost"),  # more than 4 decimal places
        ({"note": "x" * 501}, "note"),
        ({"entry_type": "adjustment"}, "entry_type"),  # not settable
    ],
)
def test_invalid_movement_is_rejected(client, item, path, bad_fields, field):
    payload = {"quantity": "10", "unit_cost": "5"} | bad_fields

    response = client.post(f"/items/{item['id']}/{path}", json=payload)

    assert response.status_code == 422
    assert [f["field"] for f in response.json()["error"]["fields"]] == [field]


@pytest.mark.parametrize("record", [opening, receive])
def test_movement_for_missing_item_is_404(client, record):
    response = record(client, 999_999, "10", "5")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "item_not_found"


@pytest.mark.parametrize("record", [opening, receive])
def test_movement_for_inactive_item_is_rejected(client, item, record):
    client.post(f"/items/{item['id']}/deactivate")

    response = record(client, item["id"], "10", "5")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "item_inactive"


def test_deactivating_keeps_the_stock(client, item):
    receive(client, item["id"], "10", "5")

    client.post(f"/items/{item['id']}/deactivate")

    assert stock_of(client, item["id"])["quantity"] == 10


# Dates and notes


def test_date_defaults_to_today_in_riyadh(client, item):
    response = receive(client, item["id"], "10", "5")

    assert response.json()["occurred_on"] == business_today().isoformat()


def test_past_date_is_kept(client, item):
    response = receive(client, item["id"], "10", "5", occurred_on="2026-01-15")

    assert response.status_code == 201
    assert response.json()["occurred_on"] == "2026-01-15"


def test_future_date_is_rejected(client, item):
    tomorrow = business_today() + timedelta(days=1)

    response = receive(client, item["id"], "10", "5", occurred_on=tomorrow.isoformat())

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "date_in_future"


def test_today_in_riyadh_is_used_not_the_servers_date(monkeypatch, client, item):
    """At 01:00 in Riyadh it is still yesterday in UTC; Riyadh's date must win."""
    import app.services.stock as stock_service

    monkeypatch.setattr(stock_service, "business_today", lambda: date(2026, 3, 2))

    response = receive(client, item["id"], "10", "5")

    assert response.json()["occurred_on"] == "2026-03-02"


def test_note_is_stored_without_surrounding_whitespace(client, item):
    response = receive(client, item["id"], "10", "5", note="  Supplier: Al Noor  ")

    assert response.json()["note"] == "Supplier: Al Noor"
