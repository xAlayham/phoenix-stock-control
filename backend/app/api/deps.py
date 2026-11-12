from typing import Annotated, Any

from fastapi import Cookie, Depends, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.errors import AppError
from app.permissions import PermissionCode
from app.services.auth import CurrentUser, user_for_token

SessionDep = Annotated[Session, Depends(get_session)]

SESSION_COOKIE = "phoenix_session"


def current_user(
    session: SessionDep,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> CurrentUser:
    """The logged-in user, from the session cookie. 401 if there is none."""
    user = user_for_token(session, token) if token else None
    if user is None:
        raise AppError(status.HTTP_401_UNAUTHORIZED, "not_authenticated", "Log in first")
    return user


CurrentUserDep = Annotated[CurrentUser, Depends(current_user)]


def require(permission: PermissionCode) -> Any:
    """Endpoint dependency: 403 unless the logged-in user has `permission`.

    Use as `@router.post(..., dependencies=[require(PermissionCode.ITEMS_MANAGE)])`.
    """

    def check(user: CurrentUserDep) -> None:
        if permission not in user.permissions:
            raise AppError(
                status.HTTP_403_FORBIDDEN,
                "permission_denied",
                f"You don't have permission to do this ({permission})",
                details={"permission": permission},
            )

    return Depends(check)
