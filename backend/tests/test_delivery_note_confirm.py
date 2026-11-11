from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models import ItemBalance, StockLedgerEntry
from app.services.stock import business_today


@pytest.fixture
def customer(client):
    return client.post("/customers", json={"name": "Al Noor Trading"}).json()


@pytest.fixture
def stocked(client, create_item):
    """Two items with stock: chickpeas 400 kg (avg 4.75), cumin 50 kg at 14."""
    chickpeas = create_item(code=1, name_en="Chickpeas")
    cumin = create_item(code=2, name_en="Cumin")
    for item_id, quantity, cost in [
        (chickpeas["id"], "100", "4"),
        (chickpeas["id"], "300", "5"),
        (cumin["id"], "50", "14"),
    ]:
        client.post(f"/items/{item_id}/receipts", json={"quantity": quantity, "unit_cost": cost})
    return chickpeas, cumin


def draft(client, customer, lines, **fields):
    response = client.post(
        "/delivery-notes",
        json={"customer_id": customer["id"], "po_number": "PO-1", "lines": lines} | fields,
    )
    assert response.status_code == 201, response.text
    return response.json()


def line(item, quantity, unit_price="7"):
    return {"item_id": item["id"], "quantity": quantity, "unit_price": unit_price}


def confirm(client, note):
    return client.post(f"/delivery-notes/{note['id']}/confirm")


def stock_of(client, item):
    return Decimal(client.get(f"/items/{item['id']}/stock").json()["quantity"])


def error_code(response):
    return response.json()["error"]["code"]


def test_confirming_deducts_stock_and_assigns_number_1(client, customer, stocked):
    chickpeas, cumin = stocked
    note = draft(client, customer, [line(chickpeas, "150"), line(cumin, "20", "16")])

    response = confirm(client, note)

    assert response.status_code == 200
    confirmed = response.json()
    assert confirmed["status"] == "confirmed"
    assert confirmed["number"] == 1
    assert confirmed["confirmed_at"] is not None
    assert stock_of(client, chickpeas) == 250
    assert stock_of(client, cumin) == 30


def test_profit_uses_the_average_cost_at_confirmation(client, customer, stocked):
    """The chickpea example from docs/design/ledger.md: 150 kg sold at 7.00."""
    chickpeas, _ = stocked
    note = draft(client, customer, [line(chickpeas, "150", "7")])

    confirmed = confirm(client, note).json()

    [chickpea_line] = confirmed["lines"]
    assert Decimal(chickpea_line["line_total"]) == Decimal("1050")
    assert Decimal(chickpea_line["cost"]) == Decimal("712.50")  # 150 x 4.75
    assert Decimal(chickpea_line["profit"]) == Decimal("337.50")
    assert Decimal(confirmed["total_cost"]) == Decimal("712.50")
    assert Decimal(confirmed["profit"]) == Decimal("337.50")


def test_a_draft_has_no_cost_or_profit(client, customer, stocked):
    note = draft(client, customer, [line(stocked[0], "10")])

    assert note["total_cost"] is None
    assert note["profit"] is None
    assert note["lines"][0]["cost"] is None


def test_later_purchases_do_not_change_past_profit(client, customer, stocked):
    chickpeas, _ = stocked
    note = confirm(client, draft(client, customer, [line(chickpeas, "150", "7")])).json()

    client.post(f"/items/{chickpeas['id']}/receipts", json={"quantity": "1000", "unit_cost": "9"})

    again = client.get(f"/delivery-notes/{note['id']}").json()
    assert Decimal(again["profit"]) == Decimal("337.50")


def test_each_line_becomes_a_delivery_entry_in_the_ledger(client, session, customer, stocked):
    chickpeas, cumin = stocked
    note = draft(client, customer, [line(chickpeas, "150"), line(cumin, "20")])

    confirm(client, note)

    entries = session.execute(
        select(StockLedgerEntry.item_id, StockLedgerEntry.quantity, StockLedgerEntry.unit_cost)
        .where(StockLedgerEntry.entry_type == "delivery")
        .order_by(StockLedgerEntry.item_id)
    ).all()
    assert entries == [
        (chickpeas["id"], Decimal("-150"), Decimal("4.75")),
        (cumin["id"], Decimal("-20"), Decimal("14")),
    ]


def test_numbers_follow_each_other(client, customer, stocked):
    notes = [draft(client, customer, [line(stocked[0], "10")]) for _ in range(3)]

    numbers = [confirm(client, note).json()["number"] for note in notes]

    assert numbers == [1, 2, 3]


def test_not_enough_stock_lists_every_short_line_and_changes_nothing(
    client, session, customer, stocked
):
    chickpeas, cumin = stocked
    note = draft(client, customer, [line(chickpeas, "500"), line(cumin, "60")])

    response = confirm(client, note)

    assert response.status_code == 409
    assert error_code(response) == "insufficient_stock"
    details = response.json()["error"]["details"]
    assert [(d["item_code"], d["requested"], d["available"]) for d in details] == [
        (1, "500.000", "400.000"),
        (2, "60.000", "50.000"),
    ]
    assert client.get(f"/delivery-notes/{note['id']}").json()["status"] == "draft"
    assert (stock_of(client, chickpeas), stock_of(client, cumin)) == (400, 50)
    deliveries = select(func.count()).where(StockLedgerEntry.entry_type == "delivery")
    assert session.scalar(deliveries) == 0


def test_a_failed_confirmation_does_not_use_up_a_number(client, customer, stocked):
    chickpeas, _ = stocked
    too_big = draft(client, customer, [line(chickpeas, "9999")])
    fits = draft(client, customer, [line(chickpeas, "10")])

    assert confirm(client, too_big).status_code == 409
    assert confirm(client, fits).json()["number"] == 1


def test_one_short_line_stops_the_whole_note(client, customer, stocked):
    chickpeas, cumin = stocked
    note = draft(client, customer, [line(chickpeas, "10"), line(cumin, "51")])

    assert confirm(client, note).status_code == 409
    assert stock_of(client, chickpeas) == 400  # the line that fitted was not deducted either


def test_an_item_without_any_stock_is_short(client, customer, create_item):
    empty = create_item(code=9, name_en="Freekeh")
    note = draft(client, customer, [line(empty, "1")])

    response = confirm(client, note)

    assert error_code(response) == "insufficient_stock"
    assert response.json()["error"]["details"][0]["available"] == "0.000"


def test_confirming_twice_is_refused_and_deducts_once(client, customer, stocked):
    chickpeas, _ = stocked
    note = draft(client, customer, [line(chickpeas, "10")])
    confirm(client, note)

    response = confirm(client, note)

    assert response.status_code == 409
    assert error_code(response) == "delivery_note_not_draft"
    assert stock_of(client, chickpeas) == 390


def test_an_empty_note_cannot_be_confirmed(client, customer):
    note = draft(client, customer, [])

    response = confirm(client, note)

    assert response.status_code == 422
    assert error_code(response) == "delivery_note_empty"


def test_an_inactive_customer_blocks_confirmation(client, customer, stocked):
    note = draft(client, customer, [line(stocked[0], "10")])
    client.post(f"/customers/{customer['id']}/deactivate")

    response = confirm(client, note)

    assert response.status_code == 409
    assert error_code(response) == "customer_inactive"


def test_an_inactive_item_blocks_confirmation(client, customer, stocked):
    chickpeas, cumin = stocked
    note = draft(client, customer, [line(chickpeas, "10"), line(cumin, "1")])
    client.post(f"/items/{cumin['id']}/deactivate")

    response = confirm(client, note)

    assert response.status_code == 409
    assert error_code(response) == "item_inactive"
    assert response.json()["error"]["details"] == {"item_codes": [2]}
    assert stock_of(client, chickpeas) == 400


def test_confirming_a_missing_note_is_404(client):
    response = client.post("/delivery-notes/999999/confirm")

    assert response.status_code == 404
    assert error_code(response) == "delivery_note_not_found"


def test_a_confirmed_note_is_locked_for_editing_and_deleting(client, customer, stocked):
    note = confirm(client, draft(client, customer, [line(stocked[0], "10")])).json()

    assert error_code(client.patch(f"/delivery-notes/{note['id']}", json={"po_number": "X"})) == (
        "delivery_note_not_draft"
    )
    assert error_code(client.delete(f"/delivery-notes/{note['id']}")) == "delivery_note_not_draft"


# Dates


def test_a_note_dated_in_the_future_is_confirmed_as_of_today(client, session, customer, stocked):
    tomorrow = business_today() + timedelta(days=1)
    note = draft(client, customer, [line(stocked[0], "10")], delivery_date=tomorrow.isoformat())

    confirmed = confirm(client, note).json()

    assert confirmed["delivery_date"] == business_today().isoformat()
    entry_date = session.scalar(
        select(StockLedgerEntry.occurred_on).where(StockLedgerEntry.entry_type == "delivery")
    )
    assert entry_date == business_today()


def test_a_past_date_is_kept(client, session, customer, stocked):
    note = draft(client, customer, [line(stocked[0], "10")], delivery_date="2026-11-01")

    confirmed = confirm(client, note).json()

    assert confirmed["delivery_date"] == "2026-11-01"
    entry_date = session.scalar(
        select(StockLedgerEntry.occurred_on).where(StockLedgerEntry.entry_type == "delivery")
    )
    assert entry_date.isoformat() == "2026-11-01"


# The customer's name as printed


def test_a_confirmed_note_keeps_the_customer_name_it_was_confirmed_with(client, customer, stocked):
    confirmed = confirm(client, draft(client, customer, [line(stocked[0], "10")])).json()
    still_draft = draft(client, customer, [line(stocked[0], "10")])

    client.patch(f"/customers/{customer['id']}", json={"name": "Al Noor Group"})

    assert client.get(f"/delivery-notes/{confirmed['id']}").json()["customer_name"] == (
        "Al Noor Trading"
    )
    assert client.get(f"/delivery-notes/{still_draft['id']}").json()["customer_name"] == (
        "Al Noor Group"
    )
    listed = {n["id"]: n["customer_name"] for n in client.get("/delivery-notes").json()["items"]}
    assert listed[confirmed["id"]] == "Al Noor Trading"


# Database backstops


def insert_entry(session, item_id, entry_type, quantity, line_id):
    session.execute(
        text(
            "INSERT INTO stock_ledger_entries (item_id, entry_type, quantity, unit_cost, value,"
            " occurred_on, delivery_note_line_id)"
            " VALUES (:item, :type, :qty, 1, :qty, CURRENT_DATE, :line)"
        ),
        {"item": item_id, "type": entry_type, "qty": quantity, "line": line_id},
    )


def test_a_note_line_can_only_be_delivered_once(client, session, customer, stocked):
    note = confirm(client, draft(client, customer, [line(stocked[0], "10")])).json()
    line_id = session.execute(
        text("SELECT id FROM delivery_note_lines WHERE delivery_note_id = :n"), {"n": note["id"]}
    ).scalar()

    with pytest.raises(IntegrityError, match="one_delivery_per_line"):
        insert_entry(session, stocked[0]["id"], "delivery", -1, line_id)


def test_deliveries_must_point_at_a_note_line(session, stocked):
    with pytest.raises(IntegrityError, match="delivery_has_note_line"):
        insert_entry(session, stocked[0]["id"], "delivery", -1, None)


def test_only_deliveries_point_at_a_note_line(client, session, customer, stocked):
    note = draft(client, customer, [line(stocked[0], "10")])
    line_id = session.execute(
        text("SELECT id FROM delivery_note_lines WHERE delivery_note_id = :n"), {"n": note["id"]}
    ).scalar()

    with pytest.raises(IntegrityError, match="delivery_has_note_line"):
        insert_entry(session, stocked[0]["id"], "adjustment", -1, line_id)


def test_balances_still_match_the_ledger_after_deliveries(client, session, customer, stocked):
    chickpeas, cumin = stocked
    for quantities in [("150", "20"), ("33.333", "0.001"), ("216.667", "29.999")]:
        note = draft(client, customer, [line(chickpeas, quantities[0]), line(cumin, quantities[1])])
        assert confirm(client, note).status_code == 200

    for item in stocked:
        balance = session.get(ItemBalance, item["id"])
        quantity, value = session.execute(
            select(func.sum(StockLedgerEntry.quantity), func.sum(StockLedgerEntry.value)).where(
                StockLedgerEntry.item_id == item["id"]
            )
        ).one()
        assert (balance.quantity, balance.total_value) == (quantity, value)
    # Both items are now empty, and worth exactly nothing
    assert (stock_of(client, chickpeas), stock_of(client, cumin)) == (0, 0)
    assert session.get(ItemBalance, chickpeas["id"]).total_value == 0
