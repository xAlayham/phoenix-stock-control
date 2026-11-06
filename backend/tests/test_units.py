def test_the_starting_units_exist(client):
    response = client.get("/units")

    assert response.status_code == 200
    units = {unit["code"]: unit for unit in response.json()}
    assert set(units) == {"KG", "MTR", "PCS", "SET"}
    assert units["KG"]["name_en"] == "Kilogram"
    assert units["KG"]["name_ar"] == "كيلوغرام"


def test_create_unit(client):
    response = client.post("/units", json={"code": "BAG", "name_ar": "كيس", "name_en": "Bag"})

    assert response.status_code == 201
    assert response.json()["code"] == "BAG"
    assert "BAG" in {unit["code"] for unit in client.get("/units").json()}


def test_duplicate_unit_code_is_a_conflict(client):
    response = client.post("/units", json={"code": "KG", "name_ar": "كيلو", "name_en": "Kilo"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "unit_code_taken"


def test_unit_names_are_required(client):
    response = client.post("/units", json={"code": "BAG", "name_ar": "  ", "name_en": "Bag"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
