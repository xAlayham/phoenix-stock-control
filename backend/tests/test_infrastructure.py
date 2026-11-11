# Setup check, not a feature test: proves the app, the test database and
# the fixtures in conftest.py work together. Feature tests are written first,
# by hand, per ticket.


def test_health_reaches_the_database(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_a_failed_request_rolls_back_its_changes(engine, monkeypatch):
    """The real get_session (not the test override): an error leaves nothing behind.

    Closing an uncommitted session already discards its changes; get_session's
    explicit rollback is a second guard, so this passes with either one alone.
    """
    import pytest
    from sqlalchemy import func, select
    from sqlalchemy.orm import sessionmaker

    from app import db
    from app.errors import AppError
    from app.models import Unit

    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=engine))
    request = db.get_session()
    session = next(request)
    session.add(Unit(code="TMP", name_ar="مؤقت", name_en="Temporary"))
    session.flush()

    with pytest.raises(AppError):
        request.throw(AppError(409, "anything", "the endpoint failed"))

    with db.SessionLocal() as check:
        assert check.scalar(select(func.count()).where(Unit.code == "TMP")) == 0
