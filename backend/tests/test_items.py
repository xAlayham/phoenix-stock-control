from decimal import Decimal

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def codes(response):
    return [item["code"] for item in response.json()]


# Creating


def test_create_item(client, units):
    response = client.post(
        "/items",
        json={
            "code": 1,
            "name_ar": "حمص",
            "name_en": "Chickpeas",
            "unit_id": units["KG"],
            "min_stock_level": "12.5",
        },
    )

    assert response.status_code == 201
    item = response.json()
    assert item["code"] == 1
    assert item["name_ar"] == "حمص"
    assert item["name_en"] == "Chickpeas"
    assert item["unit"]["code"] == "KG"
    assert Decimal(item["min_stock_level"]) == Decimal("12.5")
    assert item["is_active"] is True


def test_min_stock_level_defaults_to_zero(create_item):
    item = create_item()

    assert Decimal(item["min_stock_level"]) == 0


def test_whitespace_around_names_is_removed(create_item):
    item = create_item(name_ar=" كمون ", name_en="  Cumin ")

    assert item["name_ar"] == "كمون"
    assert item["name_en"] == "Cumin"


def test_duplicate_code_is_a_conflict(client, create_item, units):
    create_item(code=1)

    response = client.post(
        "/items",
        json={"code": 1, "name_ar": "عدس", "name_en": "Lentils", "unit_id": units["KG"]},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "item_code_taken"


def test_unknown_unit_is_rejected(client):
    response = client.post(
        "/items",
        json={"code": 1, "name_ar": "حمص", "name_en": "Chickpeas", "unit_id": 999_999},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "unit_not_found"


@pytest.mark.parametrize(
    "bad_fields",
    [
        {"name_ar": ""},
        {"name_en": "   "},
        {"code": 0},
        {"code": -5},
        {"code": 1.5},
        {"code": "abc"},
        {"code": "7"},  # must be a number, not text
        {"code": True},
        {"code": None},
        {"min_stock_level": "-1"},
        {"min_stock_level": "1.2345"},  # more than 3 decimal places
        {"is_active": False},  # not settable on create
    ],
)
def test_invalid_item_is_rejected(client, units, bad_fields):
    payload = {
        "code": 1,
        "name_ar": "حمص",
        "name_en": "Chickpeas",
        "unit_id": units["KG"],
    } | bad_fields

    response = client.post("/items", json=payload)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert [field["field"] for field in error["fields"]] == list(bad_fields)


def test_database_rejects_negative_min_stock_level(session, units):
    """The CHECK constraint is a backstop even if the API validation is bypassed."""
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO items (code, name_ar, name_en, unit_id, min_stock_level) "
                "VALUES (1, 'حمص', 'Chickpeas', :unit_id, -1)"
            ),
            {"unit_id": units["KG"]},
        )


# Reading and listing


def test_get_item(client, create_item):
    created = create_item()

    response = client.get(f"/items/{created['id']}")

    assert response.status_code == 200
    assert response.json().items() >= created.items()  # same fields, plus stock


def test_get_item_includes_its_stock(client, create_item):
    item = create_item(code=1, min_stock_level="500")
    client.post(f"/items/{item['id']}/receipts", json={"quantity": "450", "unit_cost": "4.8889"})

    body = client.get(f"/items/{item['id']}").json()

    assert Decimal(body["stock_quantity"]) == 450
    assert Decimal(body["stock_value"]) == Decimal("2200.01")  # 2200.005 rounded to SAR
    assert Decimal(body["average_cost"]) == Decimal("4.8889")
    assert body["is_low_stock"] is True


def test_get_missing_item_is_404(client):
    response = client.get("/items/999999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "item_not_found"


def test_list_is_sorted_by_code(client, create_item):
    for code in [10, 2, 1]:
        create_item(code=code)

    assert codes(client.get("/items")) == [1, 2, 10]


def test_list_hides_inactive_items_unless_asked(client, create_item):
    create_item(code=1)
    hidden = create_item(code=2)
    client.post(f"/items/{hidden['id']}/deactivate")

    assert codes(client.get("/items")) == [1]
    assert codes(client.get("/items", params={"include_inactive": True})) == [1, 2]


@pytest.mark.parametrize("query", ["chick", "CHICK", "peas", "حمص"])
def test_search_matches_part_of_either_name(client, create_item, query):
    create_item(code=1, name_ar="حمص", name_en="Chickpeas")
    create_item(code=2, name_ar="كمون", name_en="Cumin")

    assert codes(client.get("/items", params={"q": query})) == [1]


def test_search_matches_codes_that_start_with_the_query(client, create_item):
    # Names without digits, so only the code can match.
    for code, name in [(1, "Beans"), (2, "Cumin"), (10, "Lentils"), (12, "Anise"), (21, "Freekeh")]:
        create_item(code=code, name_ar="صنف", name_en=name)

    assert codes(client.get("/items", params={"q": "1"})) == [1, 10, 12]
    assert codes(client.get("/items", params={"q": "12"})) == [12]


def test_search_treats_percent_sign_literally(client, create_item):
    create_item(code=1, name_en="Chickpeas")

    assert codes(client.get("/items", params={"q": "%"})) == []


# Editing


def test_update_changes_only_the_fields_sent(client, create_item, units):
    item = create_item(name_en="Chickpeas", min_stock_level="5")

    response = client.patch(
        f"/items/{item['id']}", json={"name_en": "Chick peas", "unit_id": units["PCS"]}
    )

    assert response.status_code == 200
    updated = response.json()
    assert updated["name_en"] == "Chick peas"
    assert updated["unit"]["code"] == "PCS"
    assert updated["name_ar"] == item["name_ar"]
    assert Decimal(updated["min_stock_level"]) == 5


def test_code_cannot_be_changed(client, create_item):
    item = create_item(code=1)

    response = client.patch(f"/items/{item['id']}", json={"code": 99})

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0] == {
        "field": "code",
        "code": "extra_forbidden",
        "message": "Extra inputs are not permitted",
    }
    assert client.get(f"/items/{item['id']}").json()["code"] == 1


@pytest.mark.parametrize(
    ("bad_fields", "error_code"),
    [
        ({"name_ar": None}, "validation_error"),
        ({"name_en": ""}, "validation_error"),
        ({"min_stock_level": "-3"}, "validation_error"),
        ({"unit_id": 999_999}, "unit_not_found"),
    ],
)
def test_invalid_update_is_rejected(client, create_item, bad_fields, error_code):
    item = create_item()

    response = client.patch(f"/items/{item['id']}", json=bad_fields)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == error_code


def test_update_missing_item_is_404(client):
    response = client.patch("/items/999999", json={"name_en": "X"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "item_not_found"


# Deactivating


def test_deactivate_and_reactivate(client, create_item):
    item = create_item()

    deactivated = client.post(f"/items/{item['id']}/deactivate")
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    reactivated = client.post(f"/items/{item['id']}/activate")
    assert reactivated.status_code == 200
    assert reactivated.json()["is_active"] is True


def test_deactivated_item_can_still_be_fetched_by_id(client, create_item):
    item = create_item()
    client.post(f"/items/{item['id']}/deactivate")

    response = client.get(f"/items/{item['id']}")

    assert response.status_code == 200
    assert response.json()["is_active"] is False


def test_deactivate_missing_item_is_404(client):
    response = client.post("/items/999999/deactivate")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "item_not_found"


# Stock in the list


def stock_row(client, code):
    [row] = [item for item in client.get("/items").json() if item["code"] == code]
    return row


def test_list_includes_zero_stock_for_items_that_never_moved(client, create_item):
    create_item(code=1, min_stock_level="0")

    row = stock_row(client, 1)

    assert Decimal(row["stock_quantity"]) == 0
    assert row["average_cost"] is None
    assert row["is_low_stock"] is False  # minimum 0: never low


def test_list_includes_stock_and_average_cost(client, create_item):
    item = create_item(code=1)
    client.post(f"/items/{item['id']}/receipts", json={"quantity": "100", "unit_cost": "4"})
    client.post(f"/items/{item['id']}/receipts", json={"quantity": "300", "unit_cost": "5"})

    row = stock_row(client, 1)

    assert Decimal(row["stock_quantity"]) == 400
    assert Decimal(row["average_cost"]) == Decimal("4.75")


@pytest.mark.parametrize(
    ("stock", "minimum", "low"),
    [("39.999", "40", True), ("40", "40", False), ("41", "40", False), ("0", "0", False)],
)
def test_low_stock_means_below_the_minimum(client, create_item, stock, minimum, low):
    item = create_item(code=1, min_stock_level=minimum)
    if Decimal(stock) > 0:
        client.post(f"/items/{item['id']}/receipts", json={"quantity": stock, "unit_cost": "1"})

    assert stock_row(client, 1)["is_low_stock"] is low


def test_item_with_no_stock_and_a_minimum_is_low(client, create_item):
    create_item(code=1, min_stock_level="10")

    assert stock_row(client, 1)["is_low_stock"] is True
