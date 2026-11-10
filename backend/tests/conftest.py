from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """Engine for the test database, with the schema rebuilt from migrations.

    Runs once per test run. Downgrading to an empty schema first means every
    run starts clean, and the downgrade steps of each migration get exercised.
    """
    cfg = Config(BACKEND_DIR / "alembic.ini")
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", settings.test_database_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")

    engine = create_engine(settings.test_database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """A session whose changes are all rolled back after each test.

    Everything runs inside one outer transaction that is never committed.
    If the code under test calls session.commit(), that only releases a
    savepoint inside the outer transaction, so tests stay isolated.

    Not suitable for concurrency tests, which need real commits seen by
    several connections. Those get their own fixture when we write them.
    """
    with engine.connect() as connection:
        transaction = connection.begin()
        session = Session(bind=connection, join_transaction_mode="create_savepoint")
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """HTTP client for the app, using the rolled-back test session.

    Like the real get_session, a failed request rolls back its own changes
    (to the savepoint the session is at), so tests see what production would.
    """

    def test_session() -> Iterator[Session]:
        try:
            yield session
        except Exception:
            session.rollback()
            raise

    app.dependency_overrides[get_session] = test_session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def units(client):
    """Starting unit ids by code, e.g. units["KG"]."""
    return {unit["code"]: unit["id"] for unit in client.get("/units").json()}


@pytest.fixture
def create_item(client, units):
    """Create an item through the API; any field can be overridden."""

    def create(**overrides):
        payload = {
            "code": 1,
            "name_ar": "حمص",
            "name_en": "Chickpeas",
            "unit_id": units["KG"],
        } | overrides
        response = client.post("/items", json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    return create
