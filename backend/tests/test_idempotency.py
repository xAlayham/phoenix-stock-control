import json
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.api.idempotency import fingerprint, run_idempotent
from app.models import Customer, IdempotencyRecord, Item, ItemBalance, StockLedgerEntry, Unit
from app.schemas.stock import InboundStockCreate, StockEntryRead
from app.services.stock import record_receipt
from tests.concurrency import run_in_parallel


@pytest.fixture
def item(create_item):
    return create_item()


def receive(client, item, key=None, quantity="10", unit_cost="5"):
    headers = {"Idempotency-Key": key} if key else {}
    return client.post(
        f"/items/{item['id']}/receipts",
        json={"quantity": quantity, "unit_cost": unit_cost},
        headers=headers,
    )


def entries(session, entry_type=None):
    query = select(func.count()).select_from(StockLedgerEntry)
    if entry_type:
        query = query.where(StockLedgerEntry.entry_type == entry_type)
    return session.scalar(query)


def error_code(response):
    return response.json()["error"]["code"]


# Stock movements: where the key is needed for correctness


def test_a_retried_receipt_is_recorded_once(client, session, item):
    first = receive(client, item, key="receipt-1")
    retry = receive(client, item, key="receipt-1")

    assert first.status_code == retry.status_code == 201
    assert retry.json() == first.json()
    assert retry.headers["Idempotent-Replayed"] == "true"
    assert "Idempotent-Replayed" not in first.headers
    assert entries(session) == 1
    assert session.get(ItemBalance, item["id"]).quantity == 10


def test_without_a_key_two_identical_receipts_are_two_receipts(client, session, item):
    """The problem the key solves: the server can't tell these apart on its own."""
    receive(client, item)
    receive(client, item)

    assert entries(session) == 2


def test_different_keys_are_different_actions(client, session, item):
    receive(client, item, key="receipt-1")
    receive(client, item, key="receipt-2")

    assert entries(session) == 2


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("opening-stock", {"quantity": "100", "unit_cost": "4"}),
        ("adjustments", {"quantity": "5", "unit_cost": "4", "note": "Found a sack"}),
    ],
)
def test_other_stock_movements_are_recorded_once(client, session, item, path, body):
    url = f"/items/{item['id']}/{path}"

    first = client.post(url, json=body, headers={"Idempotency-Key": "k"})
    retry = client.post(url, json=body, headers={"Idempotency-Key": "k"})

    assert first.status_code == retry.status_code == 201
    assert retry.json() == first.json()
    assert entries(session) == 1


def test_the_replayed_response_looks_like_the_original(client, item):
    """Decimals as the database stores them, in both the first answer and the replay."""
    first = receive(client, item, key="k", quantity="10", unit_cost="5")

    assert first.json()["quantity"] == "10.000"
    assert receive(client, item, key="k", quantity="10", unit_cost="5").json() == first.json()


# Misuse and failures


def test_a_key_reused_for_a_different_request_is_refused(client, session, item):
    receive(client, item, key="k", quantity="10")

    response = receive(client, item, key="k", quantity="99")

    assert response.status_code == 422
    assert error_code(response) == "idempotency_key_reused"
    assert entries(session) == 1


def test_a_key_reused_on_a_different_endpoint_is_refused(client, item):
    receive(client, item, key="k")

    response = client.post(
        f"/items/{item['id']}/opening-stock",
        json={"quantity": "10", "unit_cost": "5"},
        headers={"Idempotency-Key": "k"},
    )

    assert error_code(response) == "idempotency_key_reused"


def test_a_failed_request_is_not_remembered_and_can_be_retried(client, session, item):
    """Errors are not stored: once the cause is fixed, the same key works."""
    url = f"/items/{item['id']}/adjustments"
    body = {"quantity": "-5", "note": "Torn sack"}

    failed = client.post(url, json=body, headers={"Idempotency-Key": "k"})
    assert error_code(failed) == "insufficient_stock"
    assert session.scalar(select(func.count()).select_from(IdempotencyRecord)) == 0

    receive(client, item, key="stock-arrives")
    retried = client.post(url, json=body, headers={"Idempotency-Key": "k"})

    assert retried.status_code == 201
    assert "Idempotent-Replayed" not in retried.headers


@pytest.mark.parametrize("key", ["", "x" * 101])
def test_the_key_must_be_1_to_100_characters(client, item, key):
    response = client.post(
        f"/items/{item['id']}/receipts",
        json={"quantity": "10", "unit_cost": "5"},
        headers={"Idempotency-Key": key},
    )

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == "Idempotency-Key"


# Delivery notes


@pytest.fixture
def draft(client, item):
    receive(client, item, quantity="100")
    customer = client.post("/customers", json={"name": "Al Noor Trading"}).json()
    return client.post(
        "/delivery-notes",
        json={
            "customer_id": customer["id"],
            "po_number": "PO-1",
            "lines": [{"item_id": item["id"], "quantity": "10", "unit_price": "7"}],
        },
    ).json()


def test_a_retried_confirmation_returns_the_original_success(client, session, item, draft):
    url = f"/delivery-notes/{draft['id']}/confirm"

    first = client.post(url, headers={"Idempotency-Key": "confirm-1"})
    retry = client.post(url, headers={"Idempotency-Key": "confirm-1"})

    assert first.status_code == retry.status_code == 200
    assert retry.json() == first.json()
    assert retry.json()["number"] == 1
    assert entries(session, "delivery") == 1


def test_without_a_key_a_second_confirmation_is_an_error(client, draft):
    url = f"/delivery-notes/{draft['id']}/confirm"
    client.post(url)

    assert error_code(client.post(url)) == "delivery_note_not_draft"


def test_a_double_submitted_draft_is_created_once(client, session, item):
    customer = client.post("/customers", json={"name": "Al Noor Trading"}).json()
    body = {"customer_id": customer["id"], "po_number": "PO-1", "lines": []}

    first = client.post("/delivery-notes", json=body, headers={"Idempotency-Key": "draft-1"})
    retry = client.post("/delivery-notes", json=body, headers={"Idempotency-Key": "draft-1"})

    assert first.status_code == retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]
    assert session.scalar(select(func.count()).select_from(Customer)) == 1


def test_fingerprints_ignore_the_order_of_fields():
    a = InboundStockCreate(quantity=Decimal("10"), unit_cost=Decimal("5"))
    b = InboundStockCreate(unit_cost=Decimal("5"), quantity=Decimal("10"))

    assert fingerprint("POST /x", a) == fingerprint("POST /x", b)
    assert fingerprint("POST /x", a) != fingerprint("POST /y", a)


# Parallel retries


def test_retries_arriving_at_the_same_moment_do_the_work_once(new_session):
    """8 copies of one request, same key, at once: one does the work, 7 wait and replay."""
    with new_session() as session:
        kg = session.scalars(select(Unit).where(Unit.code == "KG")).one()
        item = Item(code=1, name_ar="حمص", name_en="Chickpeas", unit_id=kg.id)
        session.add(item)
        session.commit()
        item_id = item.id

    payload = InboundStockCreate(quantity=Decimal("10"), unit_cost=Decimal("5"))
    request_hash = fingerprint(f"POST /items/{item_id}/receipts", payload)
    responses = []

    def retry(worker: int) -> None:
        with new_session() as session:
            response = run_idempotent(
                session,
                "same-key",
                request_hash,
                lambda: record_receipt(session, item_id, payload.quantity, payload.unit_cost),
                StockEntryRead.model_validate,
                201,
            )
            responses.append(response)

    run_in_parallel(8, retry)

    replayed = [r.headers.get("Idempotent-Replayed") == "true" for r in responses]
    assert sorted(replayed) == [False] + [True] * 7
    # Everyone got the same answer. Compared as data: Postgres JSONB stores an
    # object's keys in its own order, so the replayed bytes can be ordered differently.
    bodies = [json.loads(r.body) for r in responses]
    assert all(body == bodies[0] for body in bodies)
    assert bodies[0]["quantity"] == "10.000"
    with new_session() as session:
        assert session.scalar(select(func.count()).select_from(StockLedgerEntry)) == 1
        assert session.get(ItemBalance, item_id).quantity == 10


def test_a_key_belongs_to_the_user_who_sent_it(client, session, item, make_user, log_in_as):
    """Another user sending the same key doesn't get the first user's response."""
    assert receive(client, item, key="shared").status_code == 201
    log_in_as(make_user("sami"))

    response = receive(client, item, key="shared")

    assert response.status_code == 422
    assert error_code(response) == "idempotency_key_reused"
    assert entries(session, "receipt") == 1
