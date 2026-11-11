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
def cumin(create_item):
    return create_item(code=7, name_en="Cumin")


def receive(client, item, quantity, unit_cost):
    response = client.post(
        f"/items/{item['id']}/receipts", json={"quantity": quantity, "unit_cost": unit_cost}
    )
    assert response.status_code == 201, response.text


def confirmed_note(client, customer, lines):
    """lines: [(item, quantity, unit_price)]"""
    draft = client.post(
        "/delivery-notes",
        json={
            "customer_id": customer["id"],
            "po_number": "PO-1",
            "lines": [
                {"item_id": item["id"], "quantity": qty, "unit_price": price}
                for item, qty, price in lines
            ],
        },
    ).json()
    response = client.post(f"/delivery-notes/{draft['id']}/confirm")
    assert response.status_code == 200, response.text
    return response.json()


def cancel(client, note, reason="Customer refused the goods", **headers):
    return client.post(
        f"/delivery-notes/{note['id']}/cancel", json={"reason": reason}, headers=headers
    )


def stock_of(client, item):
    body = client.get(f"/items/{item['id']}/stock").json()
    average = None if body["average_cost"] is None else Decimal(body["average_cost"])
    return Decimal(body["quantity"]), Decimal(body["total_value"]), average


def error_code(response):
    return response.json()["error"]["code"]


def test_worked_example_from_the_ledger_design(client, customer, cumin):
    """docs/design/ledger.md, all five steps, through the real API."""
    client.post(f"/items/{cumin['id']}/opening-stock", json={"quantity": "200", "unit_cost": "10"})
    first = confirmed_note(client, customer, [(cumin, "50", "15")])  # step 2
    receive(client, cumin, "100", "13")  # step 3
    confirmed_note(client, customer, [(cumin, "100", "16")])  # step 4
    assert stock_of(client, cumin) == (150, Decimal("1680.00"), Decimal("11.2"))

    cancel(client, first)  # step 5: the stock comes back at 10.00, not today's 11.20

    assert stock_of(client, cumin) == (200, Decimal("2180.00"), Decimal("10.9"))


def test_cancelling_returns_the_stock_and_keeps_the_number(client, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])

    response = cancel(client, note, reason="  Customer refused the goods  ")

    assert response.status_code == 200
    cancelled = response.json()
    assert cancelled["status"] == "cancelled"
    assert cancelled["number"] == note["number"] == 1
    assert cancelled["cancellation_reason"] == "Customer refused the goods"
    assert cancelled["cancelled_at"] is not None
    assert stock_of(client, cumin)[0] == 100


def test_each_delivery_gets_a_reversal_at_its_exact_original_value(
    client, session, customer, cumin
):
    """3 kg worth 10.00: the average is 3.333..., so 1 kg leaves worth 3.3333333,
    which is not quantity x the rounded unit cost (3.3333). The reversal must
    bring back exactly what left."""
    receive(client, cumin, "3", "3.3333")
    receive(client, cumin, "0.001", "0.1")  # makes the average a long fraction
    note = confirmed_note(client, customer, [(cumin, "1", "8")])
    value_before = session.get(ItemBalance, cumin["id"]).total_value

    cancel(client, note)

    delivery, reversal = session.scalars(
        select(StockLedgerEntry)
        .where(StockLedgerEntry.entry_type.in_(["delivery", "delivery_reversal"]))
        .order_by(StockLedgerEntry.id)
    ).all()
    assert reversal.entry_type == "delivery_reversal"
    assert reversal.reverses_entry_id == delivery.id
    assert reversal.delivery_note_line_id == delivery.delivery_note_line_id
    assert reversal.quantity == -delivery.quantity
    assert reversal.unit_cost == delivery.unit_cost
    assert reversal.value == -delivery.value
    assert reversal.value != reversal.quantity * reversal.unit_cost  # the case that matters
    assert reversal.occurred_on == business_today()
    session.expire_all()
    assert session.get(ItemBalance, cumin["id"]).total_value == value_before - delivery.value


def test_the_original_delivery_stays_in_the_history(client, session, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])

    cancel(client, note)

    types = session.scalars(select(StockLedgerEntry.entry_type).order_by(StockLedgerEntry.id)).all()
    assert types == ["receipt", "delivery", "delivery_reversal"]


def test_every_line_comes_back(client, customer, cumin, create_item):
    anise = create_item(code=3, name_en="Anise")
    receive(client, cumin, "100", "5")
    receive(client, anise, "40", "15")
    note = confirmed_note(client, customer, [(anise, "10", "20"), (cumin, "30", "8")])

    cancel(client, note)

    assert stock_of(client, cumin)[0] == 100
    assert stock_of(client, anise)[0] == 40


def test_a_cancelled_note_still_shows_its_numbers_and_profit(client, customer, cumin):
    """Kept for the record; reports leave cancelled notes out."""
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])

    cancelled = cancel(client, note).json()

    assert Decimal(cancelled["total"]) == 240
    assert Decimal(cancelled["total_cost"]) == 150


def test_numbers_are_never_reused_after_a_cancellation(client, customer, cumin):
    receive(client, cumin, "100", "5")
    first = confirmed_note(client, customer, [(cumin, "10", "8")])
    cancel(client, first)

    second = confirmed_note(client, customer, [(cumin, "10", "8")])

    assert (first["number"], second["number"]) == (1, 2)


def test_stock_returned_by_a_cancellation_can_be_delivered_again(client, customer, cumin):
    receive(client, cumin, "10", "5")
    note = confirmed_note(client, customer, [(cumin, "10", "8")])
    cancel(client, note)

    again = confirmed_note(client, customer, [(cumin, "10", "9")])

    assert again["status"] == "confirmed"
    assert stock_of(client, cumin) == (0, 0, None)


def test_an_inactive_item_can_still_be_cancelled_back_into_stock(client, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])
    client.post(f"/items/{cumin['id']}/deactivate")

    response = cancel(client, note)

    assert response.status_code == 200
    assert stock_of(client, cumin)[0] == 100


# What can't be cancelled


def test_a_draft_cannot_be_cancelled(client, customer):
    draft = client.post(
        "/delivery-notes", json={"customer_id": customer["id"], "po_number": "PO-1"}
    ).json()

    response = cancel(client, draft)

    assert response.status_code == 409
    assert error_code(response) == "delivery_note_not_confirmed"
    assert "delete it instead" in response.json()["error"]["message"]


def test_cancelling_twice_is_refused_and_returns_stock_once(client, session, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])
    cancel(client, note)

    response = cancel(client, note)

    assert response.status_code == 409
    assert error_code(response) == "delivery_note_not_confirmed"
    assert stock_of(client, cumin)[0] == 100
    reversals = select(func.count()).where(StockLedgerEntry.entry_type == "delivery_reversal")
    assert session.scalar(reversals) == 1


def test_a_cancelled_note_cannot_be_edited_deleted_or_confirmed(client, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])
    cancel(client, note)
    url = f"/delivery-notes/{note['id']}"

    assert error_code(client.patch(url, json={"po_number": "X"})) == "delivery_note_not_draft"
    assert error_code(client.delete(url)) == "delivery_note_not_draft"
    assert error_code(client.post(f"{url}/confirm")) == "delivery_note_not_draft"


@pytest.mark.parametrize("reason", ["", "   ", None, "x" * 501])
def test_a_reason_is_required(client, customer, cumin, reason):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])

    response = client.post(f"/delivery-notes/{note['id']}/cancel", json={"reason": reason})

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == "reason"


def test_cancelling_a_missing_note_is_404(client):
    response = client.post("/delivery-notes/999999/cancel", json={"reason": "x"})

    assert response.status_code == 404
    assert error_code(response) == "delivery_note_not_found"


def test_a_retried_cancellation_returns_the_original_result(client, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])

    first = cancel(client, note, **{"Idempotency-Key": "cancel-1"})
    retry = cancel(client, note, **{"Idempotency-Key": "cancel-1"})

    assert first.status_code == retry.status_code == 200
    assert retry.json() == first.json()
    assert stock_of(client, cumin)[0] == 100


def test_list_filters_cancelled_notes(client, customer, cumin):
    receive(client, cumin, "100", "5")
    kept = confirmed_note(client, customer, [(cumin, "10", "8")])
    gone = confirmed_note(client, customer, [(cumin, "10", "8")])
    cancel(client, gone)

    def ids(status):
        page = client.get("/delivery-notes", params={"status": status}).json()
        return [n["id"] for n in page["items"]]

    assert ids("cancelled") == [gone["id"]]
    assert ids("confirmed") == [kept["id"]]


def test_balances_still_match_the_ledger_after_cancellations(client, session, customer, cumin):
    receive(client, cumin, "12.345", "3.3333")
    receive(client, cumin, "7", "4.1")
    notes = [
        confirmed_note(client, customer, [(cumin, qty, "9")]) for qty in ["5", "0.001", "14.344"]
    ]
    cancel(client, notes[0])
    cancel(client, notes[2])

    balance = session.get(ItemBalance, cumin["id"])
    quantity, value = session.execute(
        select(func.sum(StockLedgerEntry.quantity), func.sum(StockLedgerEntry.value)).where(
            StockLedgerEntry.item_id == cumin["id"]
        )
    ).one()
    assert (balance.quantity, balance.total_value) == (quantity, value)


# Database backstops


def test_an_entry_can_be_reversed_only_once(client, session, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])
    cancel(client, note)
    delivery = session.scalars(
        select(StockLedgerEntry).where(StockLedgerEntry.entry_type == "delivery")
    ).one()

    with pytest.raises(IntegrityError, match="reverses_entry_id"):
        session.execute(
            text(
                "INSERT INTO stock_ledger_entries (item_id, entry_type, quantity, unit_cost,"
                " value, occurred_on, delivery_note_line_id, reverses_entry_id)"
                " VALUES (:item, 'delivery_reversal', 30, 5, 150, CURRENT_DATE, :line, :entry)"
            ),
            {"item": cumin["id"], "line": delivery.delivery_note_line_id, "entry": delivery.id},
        )


def test_a_reversal_must_say_what_it_reverses(client, session, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])
    line_id = session.execute(
        text("SELECT id FROM delivery_note_lines WHERE delivery_note_id = :n"), {"n": note["id"]}
    ).scalar()

    with pytest.raises(IntegrityError, match="reversal_points_at_entry"):
        session.execute(
            text(
                "INSERT INTO stock_ledger_entries (item_id, entry_type, quantity, unit_cost,"
                " value, occurred_on, delivery_note_line_id)"
                " VALUES (:item, 'delivery_reversal', 30, 5, 150, CURRENT_DATE, :line)"
            ),
            {"item": cumin["id"], "line": line_id},
        )


def test_a_cancelled_note_needs_a_reason_in_the_database(client, session, customer, cumin):
    receive(client, cumin, "100", "5")
    note = confirmed_note(client, customer, [(cumin, "30", "8")])

    with pytest.raises(IntegrityError, match="cancelled_has_reason"):
        session.execute(
            text("UPDATE delivery_notes SET status = 'cancelled' WHERE id = :id"),
            {"id": note["id"]},
        )
