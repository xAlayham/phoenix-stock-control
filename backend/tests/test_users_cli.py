import pytest
from sqlalchemy import select

from app.models import LoginSession, User
from app.security import verify_password
from app.services import auth
from app.users import parse, run


def answers(*replies):
    """Stands in for the password prompt, giving these replies in order."""
    queue = list(replies)
    return lambda prompt: queue.pop(0)


def users_cli(session, *argv, prompt=None):
    return run(session, parse(list(argv)), prompt or answers())


def sessions_of(session, user):
    return session.scalars(select(LoginSession).where(LoginSession.user_id == user.id)).all()


def test_creates_an_admin_with_the_password_typed_twice(session):
    message = users_cli(
        session,
        "create",
        " Ali ",
        "--name",
        "علي",
        prompt=answers("a long password", "a long password"),
    )

    user = session.scalars(select(User).where(User.username == "ali")).one()
    assert message == "Created ali (admin)."
    assert (user.display_name, user.role.name) == ("علي", "admin")
    assert verify_password(user.password_hash, "a long password")
    assert "a long password" not in user.password_hash


def test_refuses_passwords_that_dont_match(session):
    with pytest.raises(auth.UserError, match="don't match"):
        users_cli(
            session, "create", "ali", "--name", "Ali", prompt=answers("a long password", "a typo")
        )


def test_refuses_short_passwords(session):
    with pytest.raises(Exception, match="at least 10"):
        users_cli(session, "create", "ali", "--name", "Ali", prompt=answers("short", "short"))


def test_refuses_a_taken_username_or_unknown_role(session, make_user):
    make_user("ali")
    password = ("a long password", "a long password")

    with pytest.raises(auth.UserError, match="already"):
        users_cli(session, "create", "ALI", "--name", "Ali", prompt=answers(*password))
    with pytest.raises(auth.UserError, match="No role"):
        users_cli(
            session, "create", "sami", "--name", "S", "--role", "boss", prompt=answers(*password)
        )


def test_a_new_password_logs_the_user_out_everywhere_and_lifts_a_lockout(session, make_user):
    user = make_user("ali", failed_login_count=4, locked_until=auth.now())
    auth.start_session(session, user)

    users_cli(
        session, "set-password", "ali", prompt=answers("new long password", "new long password")
    )

    assert verify_password(user.password_hash, "new long password")
    assert sessions_of(session, user) == []
    assert (user.failed_login_count, user.locked_until) == (0, None)


def test_deactivating_logs_the_user_out_and_activating_lets_them_back(session, make_user):
    user = make_user("ali")
    auth.start_session(session, user)

    users_cli(session, "deactivate", "ali")
    assert not user.is_active
    assert sessions_of(session, user) == []

    users_cli(session, "activate", "ali")
    assert user.is_active


def test_unknown_user(session):
    with pytest.raises(auth.UserError, match="No user"):
        users_cli(session, "deactivate", "nobody")


def test_lists_users(session, make_user):
    make_user("ali", display_name="علي")
    make_user("sami", display_name="Sami", is_active=False)

    lines = users_cli(session, "list").splitlines()

    assert "ali\tعلي\tadmin\tactive" in lines
    assert "sami\tSami\tadmin\tinactive" in lines
