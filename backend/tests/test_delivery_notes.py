from decimal import Decimal

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.models import Customer, DeliveryNote, ItemBalance, StockLedgerEntry
from app.services.delivery_notes import can_transition
from app.services.stock import business_today


@pytest.fixture
def customer(client):
    response = client.post(
        "/customers", json={"name": "Al Noor Trading", "address": "Prince Turki St, Al Khobar"}
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def items(create_item):
    """Three items, codes 1-3."""
    return [
        create_item(code=1, name_en="Fava beans"),
        create_item(code=2, name_en="Cumin"),
        create_item(code=3, name_en="Anise"),
    ]


def line(item, quantity="10", unit_price="7.50"):
    return {"item_id": item["id"], "quantity": quantity, "unit_price": unit_price}


def create(client, **fields):
    return client.post("/delivery-notes", json={"po_number": "PO-1001"} | fields)


def error_code(response):
    return response.json()["error"]["code"]


def error_fields(response):
    return [f["field"] for f in response.json()["error"]["fields"]]


def make_confirmed(session, note_id, number=1):
    """Stand-in for confirming (5b), to test what a confirmed note refuses."""
    note = session.get(DeliveryNote, note_id)
    note.status = "confirmed"
    note.number = number
    note.customer_name = note.customer.name
    note.confirmed_at = func.now()
    session.flush()


# Creating a draft


def test_create_draft(client, customer, items):
    response = create(
        client,
        customer_id=customer["id"],
        lines=[line(items[0], "10", "7.50"), line(items[1], "2.5", "16")],
    )

    assert response.status_code == 201
    note = response.json()
    assert note["status"] == "draft"
    assert note["number"] is None
    assert note["customer"]["name"] == "Al Noor Trading"
    assert note["po_number"] == "PO-1001"
    assert [(ln["line_no"], ln["item"]["code"]) for ln in note["lines"]] == [(1, 1), (2, 2)]
    assert Decimal(note["lines"][0]["line_total"]) == 75
    assert Decimal(note["total"]) == 115


def test_date_defaults_to_today_and_location_to_the_customer_address(client, customer):
    note = create(client, customer_id=customer["id"]).json()

    assert note["delivery_date"] == business_today().isoformat()
    assert note["delivery_location"] == "Prince Turki St, Al Khobar"


def test_date_and_location_can_be_given(client, customer):
    note = create(
        client,
        customer_id=customer["id"],
        delivery_date="2026-11-01",
        delivery_location="Warehouse 4, Dammam",
    ).json()

    assert note["delivery_date"] == "2026-11-01"
    assert note["delivery_location"] == "Warehouse 4, Dammam"


def test_a_draft_can_start_without_lines(client, customer):
    response = create(client, customer_id=customer["id"])

    assert response.status_code == 201
    assert response.json()["lines"] == []


def test_totals_round_to_halalas_from_the_exact_sum(client, customer, items):
    note = create(
        client,
        customer_id=customer["id"],
        lines=[line(items[0], "12.345", "3.3333"), line(items[1], "0.005", "1")],
    ).json()

    # 41.1495885 and 0.005: each rounds alone to 41.15 and 0.01, but the total
    # is the exact sum 41.1545885 rounded once, 41.15
    assert [Decimal(ln["line_total"]) for ln in note["lines"]] == [
        Decimal("41.15"),
        Decimal("0.01"),
    ]
    assert Decimal(note["total"]) == Decimal("41.15")


def test_a_draft_moves_no_stock(client, session, customer, items):
    client.post(f"/items/{items[0]['id']}/receipts", json={"quantity": "100", "unit_cost": "4"})

    create(client, customer_id=customer["id"], lines=[line(items[0], "60")])

    assert session.get(ItemBalance, items[0]["id"]).quantity == 100
    assert session.scalar(select(func.count()).select_from(StockLedgerEntry)) == 1


# The customer: picked, or typed


def test_typed_name_of_an_existing_customer_uses_that_customer(client, session, customer):
    count_before = session.scalar(select(func.count()).select_from(Customer))

    note = create(client, customer_name="  al noor TRADING ").json()

    assert note["customer"]["id"] == customer["id"]
    assert session.scalar(select(func.count()).select_from(Customer)) == count_before


def test_typed_new_name_creates_the_customer(client, session):
    note = create(client, customer_name="Madina Market").json()

    created = session.get(Customer, note["customer"]["id"])
    assert created.name == "Madina Market"
    assert created.is_active
    assert note["customer"]["code"] > 0


def test_typed_name_shared_by_two_customers_must_be_picked(client, session):
    client.post("/customers", json={"name": "Al Noor"})
    client.post("/customers", json={"name": "al noor"})

    response = create(client, customer_name="Al Noor")

    assert response.status_code == 409
    assert error_code(response) == "customer_ambiguous"
    assert session.scalar(select(func.count()).select_from(DeliveryNote)) == 0


def test_typed_name_ignores_inactive_customers(client, customer):
    client.post(f"/customers/{customer['id']}/deactivate")

    note = create(client, customer_name="Al Noor Trading").json()

    assert note["customer"]["id"] != customer["id"]


@pytest.mark.parametrize("fields", [{}, {"customer_id": 1, "customer_name": "X"}])
def test_exactly_one_way_of_giving_the_customer(client, fields):
    response = create(client, **fields)

    assert response.status_code == 422
    assert error_code(response) == "customer_required"


def test_unknown_customer_id_is_rejected(client):
    response = create(client, customer_id=999_999)

    assert response.status_code == 422
    assert error_code(response) == "customer_not_found"


def test_inactive_customer_is_rejected(client, customer):
    client.post(f"/customers/{customer['id']}/deactivate")

    response = create(client, customer_id=customer["id"])

    assert response.status_code == 409
    assert error_code(response) == "customer_inactive"


# Validation


@pytest.mark.parametrize("po_number", ["", "   ", None, "x" * 65])
def test_po_number_is_required(client, customer, po_number):
    response = create(client, customer_id=customer["id"], po_number=po_number)

    assert response.status_code == 422
    assert error_fields(response) == ["po_number"]


def test_up_to_eight_lines(client, customer, create_item):
    many = [create_item(code=code, name_en=f"Item {code}") for code in range(1, 10)]

    assert (
        create(client, customer_id=customer["id"], lines=[line(i) for i in many[:8]]).status_code
        == 201
    )
    response = create(client, customer_id=customer["id"], lines=[line(i) for i in many])
    assert response.status_code == 422
    assert error_fields(response) == ["lines"]


def test_an_item_appears_only_once(client, customer, items):
    response = create(client, customer_id=customer["id"], lines=[line(items[0]), line(items[0])])

    assert response.status_code == 422
    assert error_fields(response) == ["lines"]


@pytest.mark.parametrize(
    ("bad", "field"),
    [
        ({"quantity": "0"}, "lines.0.quantity"),
        ({"quantity": "1.2345"}, "lines.0.quantity"),
        ({"unit_price": "-1"}, "lines.0.unit_price"),
        ({"unit_price": "1.23456"}, "lines.0.unit_price"),
    ],
)
def test_invalid_line_is_rejected(client, customer, items, bad, field):
    response = create(client, customer_id=customer["id"], lines=[line(items[0]) | bad])

    assert response.status_code == 422
    assert error_fields(response) == [field]


def test_unknown_item_is_rejected(client, customer):
    response = create(
        client,
        customer_id=customer["id"],
        lines=[{"item_id": 999_999, "quantity": "1", "unit_price": "1"}],
    )

    assert response.status_code == 422
    assert error_code(response) == "item_not_found"


def test_inactive_item_is_rejected(client, customer, items):
    client.post(f"/items/{items[0]['id']}/deactivate")

    response = create(client, customer_id=customer["id"], lines=[line(items[0])])

    assert response.status_code == 409
    assert error_code(response) == "item_inactive"


# Reading and listing


def test_get_delivery_note(client, customer, items):
    created = create(client, customer_id=customer["id"], lines=[line(items[0])]).json()

    response = client.get(f"/delivery-notes/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_missing_delivery_note_is_404(client):
    response = client.get("/delivery-notes/999999")

    assert response.status_code == 404
    assert error_code(response) == "delivery_note_not_found"


def test_list_is_newest_first_with_totals(client, customer, items):
    first = create(client, customer_id=customer["id"], po_number="PO-1").json()
    second = create(
        client, customer_id=customer["id"], po_number="PO-2", lines=[line(items[0], "2", "5")]
    ).json()

    page = client.get("/delivery-notes").json()

    assert [n["id"] for n in page["items"]] == [second["id"], first["id"]]
    assert page["items"][0]["line_count"] == 1
    assert Decimal(page["items"][0]["total"]) == 10
    assert page["next_before_id"] is None


def test_list_filters_by_status_and_customer(client, session, customer):
    other = client.post("/customers", json={"name": "Zahra Foods"}).json()
    draft = create(client, customer_id=customer["id"]).json()
    confirmed = create(client, customer_id=customer["id"]).json()
    elsewhere = create(client, customer_id=other["id"]).json()
    make_confirmed(session, confirmed["id"])

    def ids(**params):
        return [n["id"] for n in client.get("/delivery-notes", params=params).json()["items"]]

    assert ids(status="draft") == [elsewhere["id"], draft["id"]]
    assert ids(status="confirmed") == [confirmed["id"]]
    assert ids(customer_id=customer["id"]) == [confirmed["id"], draft["id"]]
    assert client.get("/delivery-notes", params={"status": "lost"}).status_code == 422


def test_list_filters_by_delivery_date(client, customer):
    dated = {
        day: create(client, customer_id=customer["id"], delivery_date=day).json()["id"]
        for day in ("2026-10-31", "2026-11-01", "2026-11-15", "2026-11-30", "2026-12-01")
    }

    def days(**params):
        response = client.get("/delivery-notes", params=params)
        assert response.status_code == 200, response.text
        found = {n["id"] for n in response.json()["items"]}
        return sorted(day for day, note_id in dated.items() if note_id in found)

    # Both ends included: November is the 1st to the 30th.
    assert days(date_from="2026-11-01", date_to="2026-11-30") == [
        "2026-11-01",
        "2026-11-15",
        "2026-11-30",
    ]
    assert days(date_from="2026-11-30") == ["2026-11-30", "2026-12-01"]
    assert days(date_to="2026-10-31") == ["2026-10-31"]
    assert days(date_from="2026-11-15", date_to="2026-11-15") == ["2026-11-15"]


def test_list_date_filter_combines_with_the_others(client, session, customer):
    other = client.post("/customers", json={"name": "Zahra Foods"}).json()
    ours = create(client, customer_id=customer["id"], delivery_date="2026-11-10").json()
    create(client, customer_id=other["id"], delivery_date="2026-11-10")
    create(client, customer_id=customer["id"], delivery_date="2026-09-10")

    response = client.get(
        "/delivery-notes",
        params={"customer_id": customer["id"], "date_from": "2026-11-01", "date_to": "2026-11-30"},
    )

    assert [n["id"] for n in response.json()["items"]] == [ours["id"]]


def test_list_refuses_a_backwards_date_range(client):
    response = client.get(
        "/delivery-notes", params={"date_from": "2026-11-30", "date_to": "2026-11-01"}
    )

    assert response.status_code == 422
    assert error_code(response) == "date_range_invalid"


def test_list_is_paged(client, customer):
    ids = [create(client, customer_id=customer["id"]).json()["id"] for _ in range(5)]

    first = client.get("/delivery-notes", params={"limit": 2}).json()
    second = client.get(
        "/delivery-notes", params={"limit": 2, "before_id": first["next_before_id"]}
    ).json()

    assert [n["id"] for n in first["items"]] == ids[:2:-1][:2]
    assert [n["id"] for n in second["items"]] == [ids[2], ids[1]]


# Editing a draft


def test_edit_changes_only_what_is_sent(client, customer, items):
    note = create(client, customer_id=customer["id"], lines=[line(items[0])]).json()

    response = client.patch(f"/delivery-notes/{note['id']}", json={"po_number": "PO-2002"})

    assert response.status_code == 200
    edited = response.json()
    assert edited["po_number"] == "PO-2002"
    assert edited["lines"] == note["lines"]
    assert edited["delivery_location"] == note["delivery_location"]


def test_edit_replaces_all_lines_and_renumbers_them(client, customer, items):
    note = create(client, customer_id=customer["id"], lines=[line(items[0]), line(items[1])]).json()

    edited = client.patch(
        f"/delivery-notes/{note['id']}", json={"lines": [line(items[2], "3"), line(items[0], "4")]}
    ).json()

    assert [
        (ln["line_no"], ln["item"]["code"], Decimal(ln["quantity"])) for ln in edited["lines"]
    ] == [
        (1, 3, 3),
        (2, 1, 4),
    ]


def test_edit_can_change_the_customer_by_name(client, customer):
    note = create(client, customer_id=customer["id"]).json()

    edited = client.patch(
        f"/delivery-notes/{note['id']}", json={"customer_name": "Madina Market"}
    ).json()

    assert edited["customer"]["name"] == "Madina Market"


@pytest.mark.parametrize("cleared", [None, ""])
def test_edit_can_clear_the_location(client, customer, cleared):
    note = create(client, customer_id=customer["id"]).json()

    edited = client.patch(
        f"/delivery-notes/{note['id']}", json={"delivery_location": cleared}
    ).json()

    assert edited["delivery_location"] is None


def test_edit_rejects_bad_lines_and_keeps_the_old_ones(client, customer, items):
    note = create(client, customer_id=customer["id"], lines=[line(items[0])]).json()

    response = client.patch(
        f"/delivery-notes/{note['id']}", json={"lines": [line(items[1]), line(items[1])]}
    )

    assert response.status_code == 422
    assert client.get(f"/delivery-notes/{note['id']}").json()["lines"] == note["lines"]


def test_a_confirmed_note_cannot_be_edited(client, session, customer):
    note = create(client, customer_id=customer["id"]).json()
    make_confirmed(session, note["id"])

    response = client.patch(f"/delivery-notes/{note['id']}", json={"po_number": "PO-9"})

    assert response.status_code == 409
    assert error_code(response) == "delivery_note_not_draft"


def test_edit_missing_note_is_404(client):
    response = client.patch("/delivery-notes/999999", json={"po_number": "X"})

    assert response.status_code == 404


# Deleting a draft


def test_delete_a_draft(client, session, customer, items):
    note = create(client, customer_id=customer["id"], lines=[line(items[0])]).json()

    response = client.delete(f"/delivery-notes/{note['id']}")

    assert response.status_code == 204
    assert client.get(f"/delivery-notes/{note['id']}").status_code == 404
    lines = session.execute(text("SELECT count(*) FROM delivery_note_lines")).scalar()
    assert lines == 0


def test_a_confirmed_note_cannot_be_deleted(client, session, customer):
    note = create(client, customer_id=customer["id"]).json()
    make_confirmed(session, note["id"])

    response = client.delete(f"/delivery-notes/{note['id']}")

    assert response.status_code == 409
    assert error_code(response) == "delivery_note_not_draft"


# The state machine


@pytest.mark.parametrize(
    ("current", "target", "allowed"),
    [
        ("draft", "confirmed", True),
        ("confirmed", "cancelled", True),
        ("draft", "cancelled", False),  # a draft is deleted, not cancelled
        ("confirmed", "draft", False),  # no going back
        ("cancelled", "confirmed", False),
        ("cancelled", "draft", False),
    ],
)
def test_allowed_transitions(current, target, allowed):
    assert can_transition(current, target) is allowed


# Database backstops


def insert_note(session, customer_id, status, number):
    cancelled = status == "cancelled"
    session.execute(
        text(
            "INSERT INTO delivery_notes (customer_id, po_number, delivery_date, status, number,"
            " customer_name, confirmed_at, cancelled_at, cancellation_reason)"
            " VALUES (:customer_id, 'PO', CURRENT_DATE, :status, :number, 'Al Noor', now(),"
            " :cancelled_at, :reason)"
        ),
        {
            "customer_id": customer_id,
            "status": status,
            "number": number,
            "cancelled_at": "2026-11-11" if cancelled else None,
            "reason": "test" if cancelled else None,
        },
    )


@pytest.mark.parametrize(
    ("status", "number"), [("draft", 1), ("confirmed", None), ("cancelled", None)]
)
def test_only_confirmed_and_cancelled_notes_have_a_number(session, customer, status, number):
    with pytest.raises(IntegrityError, match="number_only_once_confirmed"):
        insert_note(session, customer["id"], status, number)


def test_numbers_are_unique(session, customer):
    insert_note(session, customer["id"], "confirmed", 7)

    with pytest.raises(IntegrityError, match="uq_delivery_notes_number"):
        insert_note(session, customer["id"], "cancelled", 7)


def test_database_allows_at_most_eight_lines(client, session, customer, items):
    note = create(client, customer_id=customer["id"]).json()

    with pytest.raises(IntegrityError, match="line_no_in_range"):
        session.execute(
            text(
                "INSERT INTO delivery_note_lines"
                " (delivery_note_id, line_no, item_id, quantity, unit_price)"
                " VALUES (:note, 9, :item, 1, 1)"
            ),
            {"note": note["id"], "item": items[0]["id"]},
        )


def test_a_failed_edit_changes_nothing(client, customer, items):
    """The new lines are checked after the old ones are removed; a failure must undo that."""
    note = create(client, customer_id=customer["id"], lines=[line(items[0])]).json()
    client.post(f"/items/{items[2]['id']}/deactivate")

    response = client.patch(
        f"/delivery-notes/{note['id']}", json={"po_number": "PO-NEW", "lines": [line(items[2])]}
    )

    assert response.status_code == 409
    assert client.get(f"/delivery-notes/{note['id']}").json() == note
