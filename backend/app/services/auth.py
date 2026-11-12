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
    user = session.scalars(
        select(User).where(User.username == normalize_username(username)).with_for_update()
    ).one_or_none()
    if user is None or not user.is_active:
        verify_password(DUMMY_HASH, password)  # same time as a real check
        raise _invalid_credentials()

    moment = now()
    if user.locked_until is not None and user.locked_until > moment:
        wait = math.ceil((user.locked_until - moment).total_seconds())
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
        session.commit()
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
    session.commit()
    return user, token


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
    session.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(token)))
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
    session: Session, username: str, display_name: str, password: str, role: str
) -> User:
    """Doesn't commit."""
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
    return user


def end_all_sessions(session: Session, user: User) -> None:
    session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))


def set_password(session: Session, user: User, password: str) -> None:
    """Also logs the user out everywhere and lifts a lockout. Doesn't commit."""
    check_password_rules(password)
    user.password_hash = hash_password(password)
    user.failed_login_count = 0
    user.locked_until = None
    end_all_sessions(session, user)


def set_active(session: Session, user: User, active: bool) -> None:
    """Deactivating logs the user out everywhere. Doesn't commit."""
    user.is_active = active
    if not active:
        end_all_sessions(session, user)
