from decimal import Decimal

import pytest

from tests.stock_helpers import adjust, opening, receive, stock_of


@pytest.fixture
def item(create_item):
    return create_item()


def movements(client, item_id, **params):
    response = client.get(f"/items/{item_id}/movements", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def balances(page):
    """(type, quantity, balance quantity, balance value, balance average) per movement."""
    return [
        (
            m["entry_type"],
            Decimal(m["quantity"]),
            Decimal(m["balance_quantity"]),
            Decimal(m["balance_value"]),
            None if m["balance_average_cost"] is None else Decimal(m["balance_average_cost"]),
        )
        for m in page["items"]
    ]


def test_item_without_movements_has_empty_history(client, item):
    assert movements(client, item["id"]) == {"items": [], "next_before_id": None}


def test_history_is_newest_first_with_the_balance_after_each_movement(client, item):
    """Cumin, docs/design/ledger.md steps 1-4, with adjustments standing in for deliveries."""
    opening(client, item["id"], "200", "10")
    adjust(client, item["id"], "-50")
    receive(client, item["id"], "100", "13")
    adjust(client, item["id"], "-100")

    assert balances(movements(client, item["id"])) == [
        ("adjustment", -100, 150, 1680, Decimal("11.2")),
        ("receipt", 100, 250, 2800, Decimal("11.2")),
        ("adjustment", -50, 150, 1500, 10),
        ("opening", 200, 200, 2000, 10),
    ]


def test_movements_include_the_entry_details(client, item):
    receive(client, item["id"], "10", "5", occurred_on="2026-01-15", note="Supplier: Al Noor")

    [movement] = movements(client, item["id"])["items"]

    assert movement["entry_type"] == "receipt"
    assert Decimal(movement["unit_cost"]) == 5
    assert Decimal(movement["value"]) == 50
    assert movement["occurred_on"] == "2026-01-15"
    assert movement["note"] == "Supplier: Al Noor"


def test_newest_balance_matches_current_stock(client, item):
    receive(client, item["id"], "12.345", "3.3333")
    adjust(client, item["id"], "-2.5")
    receive(client, item["id"], "7", "4.1")

    newest = movements(client, item["id"])["items"][0]
    stock = stock_of(client, item["id"])

    assert Decimal(newest["balance_quantity"]) == stock["quantity"]
    assert Decimal(newest["balance_value"]) == stock["total_value"]
    assert Decimal(newest["balance_average_cost"]) == stock["average_cost"]


def test_empty_balance_has_no_average(client, item):
    receive(client, item["id"], "10", "5")
    adjust(client, item["id"], "-10")

    newest = movements(client, item["id"])["items"][0]

    assert Decimal(newest["balance_quantity"]) == 0
    assert newest["balance_average_cost"] is None


def test_history_is_paged_with_correct_balances_on_older_pages(client, item):
    for _ in range(5):
        receive(client, item["id"], "10", "2")  # balances 10, 20, 30, 40, 50

    first = movements(client, item["id"], limit=2)
    second = movements(client, item["id"], limit=2, before_id=first["next_before_id"])
    last = movements(client, item["id"], limit=2, before_id=second["next_before_id"])

    assert [b[2] for b in balances(first)] == [50, 40]
    assert [b[2] for b in balances(second)] == [30, 20]
    assert [b[2] for b in balances(last)] == [10]
    assert last["next_before_id"] is None


def test_exactly_full_page_has_no_next_page(client, item):
    receive(client, item["id"], "10", "2")
    receive(client, item["id"], "10", "2")

    assert movements(client, item["id"], limit=2)["next_before_id"] is None


def test_other_items_movements_are_not_included(client, create_item, item):
    other = create_item(code=2, name_en="Lentils")
    receive(client, item["id"], "10", "5")
    receive(client, other["id"], "99", "1")

    page = movements(client, item["id"])

    assert [b[2] for b in balances(page)] == [10]


def test_inactive_item_history_is_still_readable(client, item):
    receive(client, item["id"], "10", "5")
    client.post(f"/items/{item['id']}/deactivate")

    assert len(movements(client, item["id"])["items"]) == 1


def test_history_of_missing_item_is_404(client):
    response = client.get("/items/999999/movements")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "item_not_found"


@pytest.mark.parametrize("limit", [0, 501])
def test_limit_must_be_between_1_and_500(client, item, limit):
    response = client.get(f"/items/{item['id']}/movements", params={"limit": limit})

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == "limit"
