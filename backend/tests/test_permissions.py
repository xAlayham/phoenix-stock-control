import re

import pytest
from sqlalchemy import select

from app.main import app
from app.models import Permission, Role
from app.permissions import ADMIN_ROLE, PermissionCode
from tests.test_delivery_note_cancel import cancel, confirmed_note, receive, stock_of

# Every endpoint that changes something, and the permission it needs.
# A new endpoint must be added here, or test_every_change_is_listed fails.
REQUIRED = {
    "POST /units": "units.manage",
    "POST /items": "items.manage",
    "PATCH /items/{item_id}": "items.manage",
    "POST /items/{item_id}/deactivate": "items.manage",
    "POST /items/{item_id}/activate": "items.manage",
    "POST /items/{item_id}/opening-stock": "stock.receive",
    "POST /items/{item_id}/receipts": "stock.receive",
    "POST /items/{item_id}/adjustments": "stock.adjust",
    "POST /customers": "customers.manage",
    "PATCH /customers/{customer_id}": "customers.manage",
    "POST /customers/{customer_id}/deactivate": "customers.manage",
    "POST /customers/{customer_id}/activate": "customers.manage",
    "POST /delivery-notes": "delivery_notes.edit",
    "PATCH /delivery-notes/{note_id}": "delivery_notes.edit",
    "DELETE /delivery-notes/{note_id}": "delivery_notes.edit",
    "POST /delivery-notes/{note_id}/confirm": "delivery_notes.confirm",
    "POST /delivery-notes/{note_id}/cancel": "delivery_notes.cancel",
}

# Open to anyone: logging in and out, and the uptime check.
PUBLIC = {"POST /auth/login", "POST /auth/logout", "GET /health"}
# Changes any logged-in user may make to their own account.
OWN_ACCOUNT = {"POST /auth/password"}


def endpoints():
    # From the API description (/openapi.json), which lists every endpoint.
    for path, operations in app.openapi()["paths"].items():
        for method in operations:
            yield f"{method.upper()} {path}"


def call(client, endpoint):
    method, path = endpoint.split(" ")
    url = re.sub(r"\{\w+\}", "999999", path)  # ids that don't exist
    return client.request(method, url, json={})


def error_of(response):
    return response.json()["error"]


def test_every_change_is_listed():
    changes = {endpoint for endpoint in endpoints() if not endpoint.startswith("GET ")}

    assert changes - PUBLIC - OWN_ACCOUNT == set(REQUIRED)


@pytest.mark.parametrize("endpoint", sorted(set(endpoints()) - PUBLIC))
def test_every_endpoint_needs_a_login(client, endpoint):
    client.cookies.clear()

    response = call(client, endpoint)

    assert response.status_code == 401
    assert error_of(response)["code"] == "not_authenticated"


@pytest.mark.parametrize("endpoint, permission", sorted(REQUIRED.items()))
def test_a_change_is_refused_without_its_permission(
    client, make_user, log_in_as, endpoint, permission
):
    # Every permission except the one needed.
    log_in_as(make_user(permissions=[code for code in PermissionCode if code != permission]))

    response = call(client, endpoint)

    assert response.status_code == 403
    assert error_of(response)["code"] == "permission_denied"
    assert error_of(response)["details"] == {"permission": permission}


@pytest.mark.parametrize("endpoint, permission", sorted(REQUIRED.items()))
def test_its_permission_alone_is_enough(client, make_user, log_in_as, endpoint, permission):
    log_in_as(make_user(permissions=[permission]))

    response = call(client, endpoint)

    # Past the permission check: the made-up id or empty body fails instead.
    assert response.status_code in (404, 422), response.text


def test_reading_needs_no_permission(client, make_user, log_in_as, create_item):
    create_item()
    log_in_as(make_user(permissions=[]))

    assert client.get("/items").status_code == 200
    assert client.get("/delivery-notes").status_code == 200


def test_the_activity_log_needs_its_permission(client, make_user, log_in_as):
    log_in_as(make_user(permissions=[code for code in PermissionCode if code != "audit_log.view"]))
    assert client.get("/audit-log").status_code == 403

    log_in_as(make_user(permissions=["audit_log.view"]))
    assert client.get("/audit-log").status_code == 200


def test_the_permissions_in_the_database_match_the_code(session):
    stored = set(session.scalars(select(Permission.code)))

    assert stored == {code.value for code in PermissionCode}


def test_admins_can_do_everything(session):
    admin = session.scalars(select(Role).where(Role.name == ADMIN_ROLE)).one()

    assert {p.code for p in admin.permissions} == {code.value for code in PermissionCode}


def test_someone_who_may_confirm_but_not_cancel(client, make_user, log_in_as, create_item):
    """The client's rule: only admins cancel. A refused cancel changes nothing."""
    item = create_item(code=7, name_en="Cumin")
    receive(client, item, "100", "10")
    customer = client.post("/customers", json={"name": "Al Noor Trading"}).json()
    log_in_as(make_user(permissions=["delivery_notes.edit", "delivery_notes.confirm"]))

    note = confirmed_note(client, customer, [(item, "30", "14")])
    response = cancel(client, note)

    assert response.status_code == 403
    assert client.get(f"/delivery-notes/{note['id']}").json()["status"] == "confirmed"
    assert stock_of(client, item)[0] == 70
