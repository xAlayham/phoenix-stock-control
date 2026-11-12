import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.api.deps import SESSION_COOKIE
from app.services import auth
from tests.conftest import TEST_PASSWORD
from tests.test_delivery_note_cancel import cancel, confirmed_note, receive


def log(client, **filters):
    """The activity log through the API, newest first."""
    response = client.get("/audit-log", params=filters)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def actions(client, **filters):
    return [entry["action"] for entry in log(client, **filters)]


@pytest.fixture
def cumin(create_item):
    return create_item(code=7, name_en="Cumin")


@pytest.fixture
def customer(client):
    return client.post("/customers", json={"name": "Al Noor Trading"}).json()


# --- What gets recorded ---


def test_creating_an_item_records_who_and_what(client, cumin):
    [entry] = log(client, entity_type="item")

    assert entry["action"] == "item.created"
    assert entry["entity_id"] == cumin["id"]
    assert entry["actor"]["username"] == "tester"
    assert entry["before"] is None
    assert entry["after"]["code"] == 7
    assert entry["after"]["name_en"] == "Cumin"
    assert entry["after"]["min_stock_level"] == "0.000"  # Decimals as strings, as stored


def test_an_edit_records_only_the_changed_fields(client, cumin):
    client.patch(f"/items/{cumin['id']}", json={"name_en": "Cumin, brown", "min_stock_level": "0"})

    entry = log(client, action="item.updated")[0]
    assert entry["before"] == {"name_en": "Cumin"}
    assert entry["after"] == {"name_en": "Cumin, brown"}


def test_an_edit_that_changes_nothing_is_not_recorded(client, cumin):
    client.patch(f"/items/{cumin['id']}", json={"name_en": "Cumin"})
    client.post(f"/items/{cumin['id']}/activate")  # already active

    assert actions(client, entity_type="item") == ["item.created"]


def test_deactivating_and_activating(client, customer):
    client.post(f"/customers/{customer['id']}/deactivate")
    client.post(f"/customers/{customer['id']}/activate")

    assert actions(client, entity_type="customer", entity_id=customer["id"]) == [
        "customer.activated",
        "customer.deactivated",
        "customer.created",
    ]


def test_a_stock_receipt_is_recorded_once_even_when_retried(client, cumin):
    body = {"quantity": "100", "unit_cost": "10"}
    for _ in range(2):
        client.post(f"/items/{cumin['id']}/receipts", json=body, headers={"Idempotency-Key": "k1"})

    [entry] = log(client, action="stock.received")
    assert entry["after"]["item_id"] == cumin["id"]
    assert entry["after"]["quantity"] == "100.000"
    assert entry["after"]["unit_cost"] == "10.0000"


def test_a_delivery_notes_life_is_recorded(client, cumin, customer):
    receive(client, cumin, "100", "10")
    note = confirmed_note(client, customer, [(cumin, "30", "14")])
    cancel(client, note, reason="Customer refused the goods")

    entries = log(client, entity_type="delivery_note", entity_id=note["id"])

    assert [entry["action"] for entry in entries] == [
        "delivery_note.cancelled",
        "delivery_note.confirmed",
        "delivery_note.created",
    ]
    cancelled, confirmed, created = entries
    assert created["after"]["lines"] == [
        {"item_id": cumin["id"], "quantity": "30.000", "unit_price": "14.0000"}
    ]
    assert confirmed["before"] == {"status": "draft"}
    assert confirmed["after"]["status"] == "confirmed"
    assert confirmed["after"]["number"] == note["number"]
    assert cancelled["after"] == {
        "status": "cancelled",
        "cancellation_reason": "Customer refused the goods",
    }


def test_editing_and_deleting_a_draft(client, cumin, customer):
    draft = client.post(
        "/delivery-notes",
        json={
            "customer_id": customer["id"],
            "po_number": "PO-1",
            "lines": [{"item_id": cumin["id"], "quantity": "5", "unit_price": "14"}],
        },
    ).json()
    client.patch(f"/delivery-notes/{draft['id']}", json={"po_number": "PO-2"})
    client.delete(f"/delivery-notes/{draft['id']}")

    deleted, updated, _ = log(client, entity_type="delivery_note", entity_id=draft["id"])
    assert (updated["before"], updated["after"]) == ({"po_number": "PO-1"}, {"po_number": "PO-2"})
    assert deleted["action"] == "delivery_note.deleted"
    assert deleted["before"]["po_number"] == "PO-2"  # what was deleted, kept in the log
    assert deleted["after"] is None


def test_a_customer_created_by_typing_a_name_is_recorded(client, cumin):
    client.post(
        "/delivery-notes",
        json={
            "customer_name": "Gulf Supermarket",
            "po_number": "PO-1",
            "lines": [{"item_id": cumin["id"], "quantity": "5", "unit_price": "14"}],
        },
    )

    [entry] = log(client, action="customer.created")
    assert entry["after"]["name"] == "Gulf Supermarket"
    assert entry["actor"]["username"] == "tester"


# --- Failed actions leave nothing ---


def test_a_refused_change_is_not_recorded(client, cumin, customer):
    client.post("/items", json={"code": 7, "name_ar": "س", "name_en": "Copy", "unit_id": 1})
    draft = client.post(
        "/delivery-notes",
        json={
            "customer_id": customer["id"],
            "po_number": "PO-1",
            "lines": [{"item_id": cumin["id"], "quantity": "5", "unit_price": "14"}],
        },
    ).json()
    response = client.post(f"/delivery-notes/{draft['id']}/confirm")  # no stock

    assert response.status_code == 409
    assert actions(client, action="item.created") == ["item.created"]  # only cumin
    assert actions(client, action="delivery_note.confirmed") == []


# --- Logins ---


@pytest.fixture
def ali(make_user):
    return make_user("ali")


def log_in(client, username="ali", password=TEST_PASSWORD):
    client.cookies.clear()
    return client.post("/auth/login", json={"username": username, "password": password})


def test_logins_and_logouts_are_recorded(client, ali, log_in_as):
    log_in(client)
    client.post("/auth/logout")

    log_in_as(ali)
    entries = log(client, entity_type="user", entity_id=ali.id)
    assert [(e["action"], e["actor"]["username"]) for e in entries] == [
        ("auth.logged_out", "ali"),
        ("auth.logged_in", "ali"),
    ]


@pytest.mark.parametrize(
    "username, password, reason",
    [("ali", "wrong password", "wrong_password"), ("nobody", "x", "unknown_user")],
)
def test_failed_logins_are_recorded(client, ali, log_in_as, username, password, reason):
    log_in(client, username, password)

    log_in_as(ali)
    [entry] = log(client, action="auth.login_failed")
    assert entry["actor"] is None
    assert entry["after"] == {"username": username, "reason": reason}


def test_logins_refused_by_the_lockout_are_recorded(client, ali, log_in_as):
    for _ in range(11):
        log_in(client, password="wrong password")

    log_in_as(ali)
    reasons = [e["after"]["reason"] for e in log(client, action="auth.login_failed")]
    assert reasons == ["locked"] + ["wrong_password"] * 10


def test_user_changes_from_the_command_line_have_no_actor(client, session):
    user = auth.create_user(session, "sami", "Sami", "a long password", "admin")
    auth.set_password(session, user, "another long password")
    auth.set_active(session, user, False)
    session.flush()

    entries = log(client, entity_type="user", entity_id=user.id)
    assert [e["action"] for e in entries] == [
        "user.deactivated",
        "user.password_changed",
        "user.created",
    ]
    assert all(e["actor"] is None for e in entries)
    created = entries[-1]["after"]
    assert created["role"] == "admin"
    assert "password_hash" not in created


# --- Changing your own password ---


def change_password(client, current, new):
    return client.post("/auth/password", json={"current_password": current, "new_password": new})


def test_changing_your_password(client, session, ali, log_in_as):
    other_device = auth.start_session(session, ali)
    log_in_as(ali)

    response = change_password(client, TEST_PASSWORD, "a brand new password")

    assert response.status_code == 204
    assert client.get("/auth/me").json()["username"] == "ali"  # this browser stays in
    client.cookies.clear()
    client.cookies.set(SESSION_COOKIE, other_device)
    assert client.get("/auth/me").status_code == 401  # other devices are logged out
    assert log_in(client, password="a brand new password").status_code == 200
    assert actions(client, action="user.password_changed") == ["user.password_changed"]


def test_changing_your_password_needs_the_current_one(client, ali, log_in_as):
    log_in_as(ali)

    response = change_password(client, "not my password", "a brand new password")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "wrong_password"
    assert log_in(client).status_code == 200  # unchanged


def test_a_new_password_must_be_long_enough(client, ali, log_in_as):
    log_in_as(ali)

    response = change_password(client, TEST_PASSWORD, "short")

    assert response.json()["error"]["code"] == "password_too_short"


# --- The log itself ---


def test_the_log_cannot_be_edited_or_deleted(client, session, cumin):
    for statement in ("UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log"):
        with pytest.raises(DBAPIError, match="append-only"), session.begin_nested():
            session.execute(text(statement))


def test_paging_newest_first(client, create_item):
    for code in range(1, 6):
        create_item(code=code, name_en=f"Item {code}")

    first = client.get("/audit-log", params={"limit": 3}).json()
    second = client.get(
        "/audit-log", params={"limit": 3, "before_id": first["next_before_id"]}
    ).json()

    codes = [e["after"]["code"] for e in first["items"] + second["items"]]
    assert codes == [5, 4, 3, 2, 1]
    assert second["next_before_id"] is None
