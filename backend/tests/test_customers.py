import pytest


@pytest.fixture
def create_customer(client):
    """Create a customer through the API; any field can be overridden."""

    def create(**overrides):
        response = client.post("/customers", json={"name": "Al Noor Trading"} | overrides)
        assert response.status_code == 201, response.text
        return response.json()

    return create


def names(response):
    assert response.status_code == 200, response.text
    return [customer["name"] for customer in response.json()]


# Creating


def test_create_customer_with_all_fields(client):
    response = client.post(
        "/customers",
        json={
            "name": "مؤسسة النور التجارية",
            "address": "King Fahd Road, Al Khobar",
            "contact_person": "Ahmed",
            "phone": "+966 50 123 4567",
            "email": "orders@alnoor.example",
        },
    )

    assert response.status_code == 201
    customer = response.json()
    assert customer["name"] == "مؤسسة النور التجارية"
    assert customer["address"] == "King Fahd Road, Al Khobar"
    assert customer["contact_person"] == "Ahmed"
    assert customer["phone"] == "+966 50 123 4567"
    assert customer["email"] == "orders@alnoor.example"
    assert customer["is_active"] is True


def test_only_the_name_is_required(create_customer):
    customer = create_customer(name="Walk-in")

    assert customer["address"] is None
    assert customer["phone"] is None
    assert customer["email"] is None


def test_codes_are_assigned_automatically_and_increase(create_customer):
    first = create_customer(name="A")
    second = create_customer(name="B")

    assert first["code"] > 0
    assert second["code"] > first["code"]


def test_blank_optional_fields_are_stored_as_empty(create_customer):
    customer = create_customer(address="   ", contact_person="", phone=" ", email="")

    assert customer["address"] is None
    assert customer["contact_person"] is None
    assert customer["phone"] is None
    assert customer["email"] is None


def test_whitespace_around_text_is_removed(create_customer):
    customer = create_customer(name="  Al Noor  ", contact_person=" Ahmed ")

    assert customer["name"] == "Al Noor"
    assert customer["contact_person"] == "Ahmed"


def test_arabic_digits_in_phone_become_western_digits(create_customer):
    customer = create_customer(phone="٠٥٠١٢٣٤٥٦٧")

    assert customer["phone"] == "0501234567"


@pytest.mark.parametrize(
    ("bad_fields", "field"),
    [
        ({"name": ""}, "name"),
        ({"name": "   "}, "name"),
        ({"name": None}, "name"),
        ({"phone": "call me"}, "phone"),
        ({"phone": "123"}, "phone"),  # too short
        ({"email": "not-an-email"}, "email"),
        ({"code": 5}, "code"),  # assigned automatically, not settable
        ({"is_active": False}, "is_active"),
    ],
)
def test_invalid_customer_is_rejected(client, bad_fields, field):
    response = client.post("/customers", json={"name": "Al Noor"} | bad_fields)

    assert response.status_code == 422
    assert [f["field"] for f in response.json()["error"]["fields"]] == [field]


# Reading, listing and searching


def test_get_customer(client, create_customer):
    created = create_customer()

    response = client.get(f"/customers/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_get_missing_customer_is_404(client):
    response = client.get("/customers/999999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "customer_not_found"


def test_list_is_sorted_by_name(client, create_customer):
    for name in ["Zahra Foods", "Al Noor", "Madina Market"]:
        create_customer(name=name)

    assert names(client.get("/customers")) == ["Al Noor", "Madina Market", "Zahra Foods"]


def test_list_hides_inactive_customers_unless_asked(client, create_customer):
    create_customer(name="Active")
    hidden = create_customer(name="Gone")
    client.post(f"/customers/{hidden['id']}/deactivate")

    assert names(client.get("/customers")) == ["Active"]
    assert names(client.get("/customers", params={"include_inactive": True})) == [
        "Active",
        "Gone",
    ]


@pytest.mark.parametrize("query", ["noor", "NOOR", "النور", "ahmed", "0501"])
def test_search_matches_name_contact_or_phone(client, create_customer, query):
    create_customer(name="Al Noor النور", contact_person="Ahmed", phone="0501234567")
    create_customer(name="Zahra Foods", contact_person="Sara", phone="0139999999")

    assert names(client.get("/customers", params={"q": query})) == ["Al Noor النور"]


def test_search_matches_codes_that_start_with_the_query(client, create_customer):
    target = create_customer(name="Target")
    create_customer(name="Other")

    found = names(client.get("/customers", params={"q": str(target["code"])}))

    assert "Target" in found


def test_list_is_paged(client, create_customer):
    for name in ["A", "B", "C", "D", "E"]:
        create_customer(name=name)

    assert names(client.get("/customers", params={"limit": 2})) == ["A", "B"]
    assert names(client.get("/customers", params={"limit": 2, "offset": 2})) == ["C", "D"]
    assert names(client.get("/customers", params={"limit": 2, "offset": 4})) == ["E"]


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_invalid_paging_is_rejected(client, params):
    response = client.get("/customers", params=params)

    assert response.status_code == 422


# Editing


def test_update_changes_only_the_fields_sent(client, create_customer):
    customer = create_customer(name="Al Noor", phone="0501234567", contact_person="Ahmed")

    response = client.patch(f"/customers/{customer['id']}", json={"contact_person": "Sara"})

    assert response.status_code == 200
    updated = response.json()
    assert updated["contact_person"] == "Sara"
    assert updated["name"] == "Al Noor"
    assert updated["phone"] == "0501234567"


@pytest.mark.parametrize("cleared", [None, ""])
def test_optional_fields_can_be_cleared(client, create_customer, cleared):
    customer = create_customer(phone="0501234567")

    response = client.patch(f"/customers/{customer['id']}", json={"phone": cleared})

    assert response.json()["phone"] is None


@pytest.mark.parametrize(
    "bad_fields",
    [{"name": None}, {"name": " "}, {"email": "nope"}, {"code": 99}],
)
def test_invalid_update_is_rejected(client, create_customer, bad_fields):
    customer = create_customer()

    response = client.patch(f"/customers/{customer['id']}", json=bad_fields)

    assert response.status_code == 422
    assert client.get(f"/customers/{customer['id']}").json() == customer


def test_update_missing_customer_is_404(client):
    response = client.patch("/customers/999999", json={"name": "X"})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "customer_not_found"


# Deactivating


def test_deactivate_and_reactivate(client, create_customer):
    customer = create_customer()

    deactivated = client.post(f"/customers/{customer['id']}/deactivate")
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    reactivated = client.post(f"/customers/{customer['id']}/activate")
    assert reactivated.json()["is_active"] is True


def test_deactivated_customer_can_still_be_fetched(client, create_customer):
    customer = create_customer()
    client.post(f"/customers/{customer['id']}/deactivate")

    assert client.get(f"/customers/{customer['id']}").json()["is_active"] is False


def test_deactivate_missing_customer_is_404(client):
    response = client.post("/customers/999999/deactivate")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "customer_not_found"
