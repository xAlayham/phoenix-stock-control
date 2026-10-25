# Setup check, not a feature test: proves the app, the test database and
# the fixtures in conftest.py work together. Feature tests are written first,
# by hand, per ticket.


def test_health_reaches_the_database(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
