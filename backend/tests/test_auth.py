from datetime import timedelta

import pytest
from argon2 import PasswordHasher
from sqlalchemy import func, select

from app.api.deps import SESSION_COOKIE
from app.config import settings
from app.models import LoginSession, User
from app.security import token_hash, verify_password
from app.services import auth
from tests.concurrency import outcome_of, run_in_parallel
from tests.conftest import TEST_PASSWORD


def error_code(response):
    return response.json()["error"]["code"]


@pytest.fixture
def ali(make_user):
    return make_user("ali", display_name="علي")


@pytest.fixture
def anonymous(client):
    """The test client, logged out."""
    client.cookies.clear()
    return client


def log_in(client, username="ali", password=TEST_PASSWORD):
    return client.post("/auth/login", json={"username": username, "password": password})


# --- Logging in ---


def test_logging_in_sets_a_session_cookie_that_identifies_the_user(anonymous, ali):
    response = log_in(anonymous)

    assert response.status_code == 200
    assert response.json()["username"] == "ali"
    me = anonymous.get("/auth/me")
    assert me.status_code == 200
    assert me.json() == response.json()


def test_the_cookie_is_hidden_from_page_scripts_and_other_sites(anonymous, ali):
    cookie = log_in(anonymous).headers["set-cookie"].lower()

    assert cookie.startswith(f"{SESSION_COOKIE}=")
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "max-age=2592000" in cookie  # 30 days
    assert "secure" not in cookie  # plain http in development


def test_in_production_the_cookie_is_only_sent_over_https(anonymous, ali, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")

    assert "secure" in log_in(anonymous).headers["set-cookie"].lower()


def test_usernames_ignore_case_and_surrounding_spaces(anonymous, ali):
    assert log_in(anonymous, username="  ALI ").status_code == 200


@pytest.mark.parametrize("username, password", [("ali", "wrong password"), ("nobody", "x")])
def test_wrong_username_or_password_get_the_same_answer(anonymous, ali, username, password):
    response = log_in(anonymous, username, password)

    assert response.status_code == 401
    assert response.json()["error"] == {
        "code": "invalid_credentials",
        "message": "Wrong username or password",
    }
    assert SESSION_COOKIE not in anonymous.cookies


def test_a_deactivated_user_cannot_log_in(anonymous, make_user):
    make_user("ali", is_active=False)

    assert error_code(log_in(anonymous)) == "invalid_credentials"


def test_only_a_hash_of_the_token_is_stored(anonymous, session, ali):
    log_in(anonymous)
    token = anonymous.cookies[SESSION_COOKIE]

    stored = session.scalars(select(LoginSession.token_hash).where(LoginSession.user_id == ali.id))
    assert list(stored) == [token_hash(token)]
    assert token not in token_hash(token)


def test_logging_in_removes_the_users_expired_sessions(anonymous, session, ali):
    expired = LoginSession(
        token_hash="0" * 64, user_id=ali.id, expires_at=auth.now() - timedelta(days=1)
    )
    session.add(expired)
    session.flush()

    log_in(anonymous)

    assert session.get(LoginSession, expired.id) is None


def test_an_old_style_password_hash_is_upgraded_on_login(anonymous, session, make_user):
    weak = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(TEST_PASSWORD)
    user = make_user("ali", password_hash=weak)

    assert log_in(anonymous).status_code == 200

    session.refresh(user)
    assert user.password_hash != weak
    assert verify_password(user.password_hash, TEST_PASSWORD)


# --- Being logged in ---


def test_without_a_cookie_you_are_not_logged_in(anonymous):
    response = anonymous.get("/auth/me")

    assert response.status_code == 401
    assert error_code(response) == "not_authenticated"


def test_a_made_up_token_is_not_a_session(anonymous):
    anonymous.cookies.set(SESSION_COOKIE, "made-up")

    assert anonymous.get("/auth/me").status_code == 401


def test_an_expired_session_no_longer_works(anonymous, session, ali):
    token = auth.start_session(session, ali)
    stored = session.scalars(select(LoginSession).where(LoginSession.user_id == ali.id)).one()
    stored.expires_at = auth.now() - timedelta(seconds=1)
    session.flush()
    anonymous.cookies.set(SESSION_COOKIE, token)

    assert anonymous.get("/auth/me").status_code == 401


def test_deactivating_a_user_ends_their_sessions_at_once(client, session, ali, log_in_as):
    log_in_as(ali)
    assert client.get("/items").status_code == 200

    auth.set_active(session, ali, False)
    session.flush()

    assert client.get("/items").status_code == 401


def test_an_inactive_users_leftover_session_does_not_work(client, session, ali, log_in_as):
    """Even if a session row survived deactivation (e.g. made by hand), it's refused."""
    log_in_as(ali)
    ali.is_active = False
    session.flush()

    assert client.get("/items").status_code == 401


def test_me_shows_the_role_and_permissions(client, make_user, log_in_as):
    ali = make_user("ali", ["stock.receive", "items.manage"], display_name="علي")
    log_in_as(ali)

    assert client.get("/auth/me").json() == {
        "id": ali.id,
        "username": "ali",
        "display_name": "علي",
        "role": ali.role.name,
        "permissions": ["items.manage", "stock.receive"],
    }


# --- Logging out ---


def test_logging_out_ends_the_session_for_good(anonymous, ali):
    log_in(anonymous)
    token = anonymous.cookies[SESSION_COOKIE]

    response = anonymous.post("/auth/logout")

    assert response.status_code == 204
    assert SESSION_COOKIE not in anonymous.cookies  # the browser drops it
    anonymous.cookies.set(SESSION_COOKIE, token)  # a stolen copy of the cookie
    assert anonymous.get("/auth/me").status_code == 401


def test_logging_out_only_ends_this_browsers_session(anonymous, session, ali):
    other_browser = auth.start_session(session, ali)
    log_in(anonymous)

    anonymous.post("/auth/logout")

    anonymous.cookies.set(SESSION_COOKIE, other_browser)
    assert anonymous.get("/auth/me").status_code == 200


def test_logging_out_when_logged_out_is_fine(anonymous):
    assert anonymous.post("/auth/logout").status_code == 204


# --- Too many wrong passwords ---


def fail(client, times):
    for _ in range(times):
        assert error_code(log_in(client, password="wrong password")) == "invalid_credentials"


def test_a_wrong_password_is_counted_although_the_request_fails(anonymous, session, ali):
    fail(anonymous, 2)

    session.refresh(ali)
    assert ali.failed_login_count == 2


def test_the_account_locks_after_10_wrong_passwords(anonymous, ali):
    fail(anonymous, 10)

    response = log_in(anonymous)  # even the right password is refused now

    assert response.status_code == 429
    assert error_code(response) == "too_many_attempts"
    assert 899 <= response.json()["error"]["details"]["retry_after_seconds"] <= 900


def test_after_the_lockout_the_right_password_works_again(anonymous, session, ali):
    fail(anonymous, 10)
    session.refresh(ali)
    ali.locked_until = auth.now() - timedelta(seconds=1)
    session.flush()

    assert log_in(anonymous).status_code == 200


def test_a_successful_login_resets_the_count(anonymous, session, ali):
    fail(anonymous, 9)
    log_in(anonymous)
    fail(anonymous, 9)

    assert log_in(anonymous).status_code == 200


def test_parallel_wrong_guesses_are_all_counted(new_session, test_password_hash):
    """12 guesses at once: without locking the user row, several read the same
    count and the account never reaches the limit."""
    with new_session() as session:
        auth.create_user(session, "ali", "Ali", "a long enough password", "admin")
        session.commit()
    outcomes = []

    def guess(worker: int) -> None:
        with new_session() as session:
            try:
                auth.log_in(session, "ali", f"wrong guess {worker}")
            except Exception as exc:
                outcomes.append(outcome_of(exc))

    run_in_parallel(12, guess)

    assert sorted(outcomes) == ["invalid_credentials"] * 10 + ["too_many_attempts"] * 2
    with new_session() as session:
        user = session.scalars(select(User).where(User.username == "ali")).one()
        assert user.locked_until is not None
        assert session.scalar(select(func.count()).select_from(LoginSession)) == 0
