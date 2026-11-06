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


def adjust(client, item_id, quantity, note="Stock count", **extra):
    return client.post(
        f"/items/{item_id}/adjustments", json={"quantity": quantity, "note": note} | extra
    )


def ledger_totals(session, item_id):
    """(quantity, value) summed straight from the ledger, for checking the cached balance."""
    return session.execute(
        select(func.sum(StockLedgerEntry.quantity), func.sum(StockLedgerEntry.value)).where(
            StockLedgerEntry.item_id == item_id
        )
    ).one()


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
    """The cached balance always equals the ledger, to the last decimal place."""
    for quantity, unit_cost in [("12.345", "3.3333"), ("0.001", "9999.9999"), ("7", "0.0001")]:
        assert receive(client, item["id"], quantity, unit_cost).status_code == 201
    for quantity in ["-3.333", "-0.001", "5", "-7.1"]:
        assert adjust(client, item["id"], quantity).status_code == 201

    balance = session.get(ItemBalance, item["id"])
    assert (balance.quantity, balance.total_value) == ledger_totals(session, item["id"])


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


# Adjustments


def test_worked_example_from_the_ledger_design(client, item):
    """Cumin, docs/design/ledger.md steps 1-4, with adjustments standing in for deliveries."""
    opening(client, item["id"], "200", "10.00")

    out = adjust(client, item["id"], "-50").json()
    assert Decimal(out["unit_cost"]) == 10
    assert stock_of(client, item["id"]) == {
        "quantity": 150,
        "total_value": 1500,
        "average_cost": 10,
    }

    receive(client, item["id"], "100", "13.00")
    assert stock_of(client, item["id"]) == {
        "quantity": 250,
        "total_value": 2800,
        "average_cost": Decimal("11.2"),
    }

    out = adjust(client, item["id"], "-100").json()
    assert Decimal(out["unit_cost"]) == Decimal("11.2")
    assert Decimal(out["value"]) == -1120
    assert stock_of(client, item["id"]) == {
        "quantity": 150,
        "total_value": 1680,
        "average_cost": Decimal("11.2"),
    }


def test_stock_out_keeps_the_average_cost(client, item):
    receive(client, item["id"], "450", "4.8889")

    adjust(client, item["id"], "-123.456")

    assert stock_of(client, item["id"])["average_cost"] == Decimal("4.8889")


def test_stock_cannot_go_below_zero(client, session, item):
    receive(client, item["id"], "10", "5")

    response = adjust(client, item["id"], "-10.001")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "insufficient_stock"
    assert stock_of(client, item["id"])["quantity"] == 10
    assert session.scalar(select(func.count()).where(StockLedgerEntry.item_id == item["id"])) == 1


def test_stock_out_with_no_stock_is_refused(client, item):
    response = adjust(client, item["id"], "-1")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "insufficient_stock"


def test_taking_out_everything_leaves_exactly_zero_value(client, session, item):
    """3 kg for 10 SAR: 3.3333... per kg. Rounding must not leave value with no stock."""
    receive(client, item["id"], "3", "3.3333")
    receive(client, item["id"], "0.001", "1")  # makes the average a long fraction

    adjust(client, item["id"], "-1")
    adjust(client, item["id"], "-1")
    adjust(client, item["id"], "-1.001")

    balance = session.get(ItemBalance, item["id"])
    assert balance.quantity == 0
    assert balance.total_value == 0
    assert stock_of(client, item["id"])["average_cost"] is None
    assert ledger_totals(session, item["id"]) == (0, 0)


def test_stock_in_adjustment_uses_the_average_cost_by_default(client, item):
    receive(client, item["id"], "100", "4")
    receive(client, item["id"], "100", "6")

    response = adjust(client, item["id"], "10", note="Found a sack behind the shelf")

    assert response.status_code == 201
    assert Decimal(response.json()["unit_cost"]) == 5
    assert stock_of(client, item["id"]) == {
        "quantity": 210,
        "total_value": 1050,
        "average_cost": 5,
    }


def test_stock_in_adjustment_with_its_own_cost(client, item):
    receive(client, item["id"], "100", "4")

    adjust(client, item["id"], "100", unit_cost="6")

    assert stock_of(client, item["id"])["average_cost"] == 5


def test_stock_in_adjustment_without_stock_needs_a_cost(client, item):
    response = adjust(client, item["id"], "10")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unit_cost_required"


def test_stock_in_adjustment_without_stock_with_a_cost(client, item):
    response = adjust(client, item["id"], "10", unit_cost="2.5")

    assert response.status_code == 201
    assert stock_of(client, item["id"])["total_value"] == 25


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"quantity": "0", "note": "x"}, "quantity"),
        ({"quantity": "1.2345", "note": "x"}, "quantity"),
        ({"quantity": "-5"}, "note"),  # a reason is required
        ({"quantity": "-5", "note": "   "}, "note"),
        ({"quantity": "-5", "note": "x", "unit_cost": "3"}, "unit_cost"),  # out uses the average
        ({"quantity": "5", "note": "x", "unit_cost": "-3"}, "unit_cost"),
    ],
)
def test_invalid_adjustment_is_rejected(client, item, payload, field):
    response = client.post(f"/items/{item['id']}/adjustments", json=payload)

    assert response.status_code == 422
    assert [f["field"] for f in response.json()["error"]["fields"]] == [field]


def test_adjustment_for_missing_item_is_404(client):
    response = adjust(client, 999_999, "-1")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "item_not_found"


def test_adjustment_for_inactive_item_is_rejected(client, item):
    receive(client, item["id"], "10", "5")
    client.post(f"/items/{item['id']}/deactivate")

    response = adjust(client, item["id"], "-1")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "item_inactive"


def test_adjustment_records_its_reason(client, item):
    receive(client, item["id"], "10", "5")

    entry = adjust(client, item["id"], "-2", note="  Torn sack  ").json()

    assert entry["entry_type"] == "adjustment"
    assert entry["note"] == "Torn sack"
