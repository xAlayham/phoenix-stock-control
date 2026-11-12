import itertools
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import SESSION_COOKIE
from app.config import settings
from app.db import get_session
from app.main import app
from app.models import Permission, Role, User
from app.permissions import ADMIN_ROLE
from app.security import hash_password
from app.services import auth

BACKEND_DIR = Path(__file__).resolve().parents[1]

TEST_PASSWORD = "correct horse battery"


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


@pytest.fixture(scope="session")
def test_password_hash() -> str:
    """Hashed once per run: hashing is deliberately slow."""
    return hash_password(TEST_PASSWORD)


@pytest.fixture
def make_user(session: Session, test_password_hash: str) -> Callable[..., User]:
    """Create a user whose password is TEST_PASSWORD.

    permissions=None gives the admin role; a list gives the user a new role
    with exactly those permissions (an empty list: a user who can only read).
    """
    numbers = itertools.count(1)

    def make(username: str | None = None, permissions: list[str] | None = None, **fields) -> User:
        n = next(numbers)
        if permissions is None:
            role = session.scalars(select(Role).where(Role.name == ADMIN_ROLE)).one()
        else:
            role = Role(
                name=f"test-role-{n}",
                permissions=[session.get(Permission, code) for code in permissions],
            )
        defaults = {"display_name": f"User {n}", "password_hash": test_password_hash}
        user = User(username=username or f"user{n}", role=role, **(defaults | fields))
        session.add(user)
        # Saved, like a real user: a failed request's rollback mustn't take it away.
        session.commit()
        return user

    return make


@pytest.fixture
def client(session: Session, make_user) -> Iterator[TestClient]:
    """HTTP client for the app, using the rolled-back test session, logged in
    as an admin. Use log_in_as() to switch user, client.cookies.clear() to log out.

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
            client.cookies.set(SESSION_COOKIE, auth.start_session(session, make_user("tester")))
            session.commit()
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def log_in_as(session: Session, client: TestClient) -> Callable[[User], None]:
    """Make `client` act as this user, without going through the login endpoint."""

    def log_in(user: User) -> None:
        token = auth.start_session(session, user)
        session.commit()
        client.cookies.clear()  # also any cookie a login response set
        client.cookies.set(SESSION_COOKIE, token)

    return log_in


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


@pytest.fixture
def new_session(engine: Engine) -> Iterator[Callable[[], Session]]:
    """Sessions that really commit, for tests of parallel transactions.

    The normal `session` fixture runs everything in one rolled-back
    transaction, so it can't show what separate connections do at the same
    moment. Everything these sessions create is wiped afterwards.
    """
    yield sessionmaker(bind=engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE stock_ledger_entries, item_balances, delivery_note_lines,"
                " delivery_notes, items, customers, idempotency_records, audit_log, login_sessions,"
                " users"
                " RESTART IDENTITY CASCADE"
            )
        )
        connection.execute(text("ALTER SEQUENCE customer_code_seq RESTART"))
        connection.execute(text("UPDATE document_counters SET next_value = 1"))
