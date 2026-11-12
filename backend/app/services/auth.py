"""Users, logging in and out, and who is behind a request."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models import LoginSession, Role, User, role_permissions
from app.security import (
    DUMMY_HASH,
    hash_password,
    needs_rehash,
    new_token,
    token_hash,
    verify_password,
)
from app.services import audit

SESSION_LIFETIME = timedelta(days=30)
MAX_FAILED_LOGINS = 10
LOCKOUT = timedelta(minutes=15)
MIN_PASSWORD_LENGTH = 10


@dataclass(frozen=True)
class CurrentUser:
    """The logged-in user behind a request. A plain object, not a database row,
    so it stays valid whatever the request does with its database session."""

    id: int
    username: str
    display_name: str
    role: str
    permissions: frozenset[str]


def now() -> datetime:
    return datetime.now(UTC)


def normalize_username(username: str) -> str:
    return username.strip().lower()


def check_password_rules(password: str) -> None:
    # Length is what makes a password hard to guess; no rules about symbols or digits.
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "password_too_short",
            f"Passwords need at least {MIN_PASSWORD_LENGTH} characters",
        )


def _invalid_credentials() -> AppError:
    # One answer for a wrong username, a wrong password and a deactivated user,
    # so the response doesn't reveal which usernames exist.
    return AppError(
        status.HTTP_401_UNAUTHORIZED, "invalid_credentials", "Wrong username or password"
    )


def log_in(session: Session, username: str, password: str) -> tuple[User, str]:
    """Check the password and start a login session. Returns the user and the
    token for the cookie. Commits, also when the password is wrong (to count it).

    The user row is locked while checking, so parallel guesses are counted one
    by one and none slips past the limit.
    """
    name = normalize_username(username)
    user = session.scalars(
        select(User).where(User.username == name).with_for_update()
    ).one_or_none()
    if user is None or not user.is_active:
        verify_password(DUMMY_HASH, password)  # same time as a real check
        reason = "unknown_user" if user is None else "inactive"
        _log_failure(session, user, name, reason)
        raise _invalid_credentials()

    moment = now()
    if user.locked_until is not None and user.locked_until > moment:
        wait = math.ceil((user.locked_until - moment).total_seconds())
        _log_failure(session, user, name, "locked")
        raise AppError(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "too_many_attempts",
            "Too many wrong passwords. Try again later.",
            details={"retry_after_seconds": wait},
        )

    if not verify_password(user.password_hash, password):
        user.failed_login_count += 1
        if user.failed_login_count >= MAX_FAILED_LOGINS:
            user.locked_until = moment + LOCKOUT
            user.failed_login_count = 0
        _log_failure(session, user, name, "wrong_password")
        raise _invalid_credentials()

    user.failed_login_count = 0
    user.locked_until = None
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    # Housekeeping: this user's expired sessions are no longer needed.
    session.execute(
        delete(LoginSession).where(
            LoginSession.user_id == user.id, LoginSession.expires_at <= moment
        )
    )
    token = start_session(session, user)
    audit.record(session, user.id, "auth.logged_in", "user", user.id)
    session.commit()
    return user, token


def _log_failure(session: Session, user: User | None, username: str, reason: str) -> None:
    """Record a refused login and commit (with the failure count), before the error."""
    audit.record(
        session,
        None,  # nobody is logged in
        "auth.login_failed",
        "user",
        None if user is None else user.id,
        after={"username": username, "reason": reason},
    )
    session.commit()


def start_session(session: Session, user: User) -> str:
    """Store a new login session for the user; returns its token. Doesn't commit."""
    token = new_token()
    session.add(
        LoginSession(
            token_hash=token_hash(token), user_id=user.id, expires_at=now() + SESSION_LIFETIME
        )
    )
    session.flush()
    return token


def log_out(session: Session, token: str) -> None:
    user_id = session.scalar(
        delete(LoginSession)
        .where(LoginSession.token_hash == token_hash(token))
        .returning(LoginSession.user_id)
    )
    if user_id is not None:
        audit.record(session, user_id, "auth.logged_out", "user", user_id)
    session.commit()


def user_for_token(session: Session, token: str) -> CurrentUser | None:
    """The active user owning this unexpired session token, with their permissions."""
    user = session.scalars(
        select(User)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(
            LoginSession.token_hash == token_hash(token),
            LoginSession.expires_at > now(),
            User.is_active,
        )
    ).one_or_none()
    if user is None:
        return None
    permissions = session.scalars(
        select(role_permissions.c.permission_code).where(role_permissions.c.role_id == user.role_id)
    ).all()
    return CurrentUser(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role.name,
        permissions=frozenset(permissions),
    )


# --- Managing users (used by the command line tool and the seed script) ---


class UserError(Exception):
    pass


def get_user(session: Session, username: str) -> User:
    user = session.scalars(
        select(User).where(User.username == normalize_username(username))
    ).one_or_none()
    if user is None:
        raise UserError(f"No user called {username!r}")
    return user


def create_user(
    session: Session,
    username: str,
    display_name: str,
    password: str,
    role: str,
    actor_id: int | None = None,
) -> User:
    """Doesn't commit. actor_id None: from the command line or the seed script."""
    name = normalize_username(username)
    if not 3 <= len(name) <= 50:
        raise UserError("Usernames are 3 to 50 characters")
    if session.scalar(select(User.id).where(User.username == name)) is not None:
        raise UserError(f"There is already a user called {name!r}")
    role_row = session.scalars(select(Role).where(Role.name == role)).one_or_none()
    if role_row is None:
        raise UserError(f"No role called {role!r}")
    check_password_rules(password)
    user = User(
        username=name,
        display_name=display_name.strip() or name,
        password_hash=hash_password(password),
        role=role_row,
    )
    session.add(user)
    session.flush()
    after = audit.snapshot(user) | {"role": role_row.name}
    audit.record(session, actor_id, "user.created", "user", user.id, after=after)
    return user


def end_all_sessions(session: Session, user: User) -> None:
    session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))


def set_password(session: Session, user: User, password: str, actor_id: int | None = None) -> None:
    """Also logs the user out everywhere and lifts a lockout. Doesn't commit."""
    check_password_rules(password)
    audit.record(session, actor_id, "user.password_changed", "user", user.id)
    user.password_hash = hash_password(password)
    user.failed_login_count = 0
    user.locked_until = None
    end_all_sessions(session, user)


def set_active(session: Session, user: User, active: bool, actor_id: int | None = None) -> None:
    """Deactivating logs the user out everywhere. Doesn't commit."""
    if user.is_active != active:
        action = "user.activated" if active else "user.deactivated"
        audit.record(session, actor_id, action, "user", user.id)
    user.is_active = active
    if not active:
        end_all_sessions(session, user)


def change_own_password(session: Session, user_id: int, current: str, new: str) -> str:
    """For a logged-in user. Ends all their sessions, including this one, and
    returns a new session token for the browser that asked. Commits."""
    user = session.get(User, user_id, with_for_update=True)
    assert user is not None  # the caller is logged in as this user
    if not verify_password(user.password_hash, current):
        raise AppError(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "wrong_password", "The current password is wrong"
        )
    set_password(session, user, new, actor_id=user.id)
    token = start_session(session, user)
    session.commit()
    return token
