"""Logging in and out with a session cookie.

The cookie is HttpOnly (page scripts can't read it, so injected JavaScript
can't steal it) and SameSite=Lax (other websites can't make the browser send
it with a POST, which blocks cross-site request forgery). It is Secure, sent
over HTTPS only, in production.
"""

from typing import Annotated

from fastapi import APIRouter, Cookie, Response, status

from app.api.deps import SESSION_COOKIE, CurrentUserDep, SessionDep
from app.config import settings
from app.schemas.auth import LoginRequest, PasswordChange, UserRead
from app.services import auth
from app.services.auth import CurrentUser

router = APIRouter(prefix="/auth", tags=["auth"])


def _read(user: CurrentUser) -> UserRead:
    return UserRead(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
        permissions=sorted(user.permissions),
    )


def _set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(auth.SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.environment == "production",
    )


@router.post("/login", response_model=UserRead)
def log_in(payload: LoginRequest, session: SessionDep, response: Response) -> UserRead:
    user, token = auth.log_in(session, payload.username, payload.password)
    _set_cookie(response, token)
    current = auth.user_for_token(session, token)
    assert current is not None  # just created
    return _read(current)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def log_out(
    session: SessionDep, token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None
) -> Response:
    """Ends this browser's session. Fine to call when already logged out."""
    if token:
        auth.log_out(session, token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="lax")
    return response


@router.get("/me", response_model=UserRead)
def me(user: CurrentUserDep) -> UserRead:
    return _read(user)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(payload: PasswordChange, session: SessionDep, user: CurrentUserDep) -> Response:
    """Change your own password. Logs you out on every other device; this browser
    gets a fresh session."""
    token = auth.change_own_password(
        session, user.id, payload.current_password, payload.new_password
    )
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _set_cookie(response, token)
    return response
