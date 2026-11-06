"""The shared error format, independent of any one feature."""


def test_validation_errors_name_each_bad_field(client):
    response = client.post("/items", json={"code": 0, "name_ar": "حمص"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert {(field["field"], field["code"]) for field in error["fields"]} == {
        ("code", "greater_than"),
        ("name_en", "missing"),
        ("unit_id", "missing"),
    }


def test_bad_query_parameter_is_a_validation_error(client):
    response = client.get("/items", params={"include_inactive": "maybe"})

    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["field"] == "include_inactive"


def test_unknown_url_uses_the_error_format(client):
    response = client.get("/no-such-page")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_wrong_method_uses_the_error_format(client):
    response = client.delete("/units")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
