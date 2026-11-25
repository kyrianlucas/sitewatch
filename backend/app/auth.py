"""Works out who is making a request, and what they may do."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import select

from app.database import Db
from app.models import LoginSession, Role, User
from app.security import hash_token

SESSION_COOKIE = "sitewatch_session"

SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


def get_current_user(db: Db, token: SessionToken = None) -> User:
    """Find the logged-in user, or refuse the request."""
    user = None
    if token:
        user = db.scalar(
            select(User)
            .join(LoginSession)
            .where(
                LoginSession.token_hash == hash_token(token),
                LoginSession.expires_at > datetime.now(UTC),
            )
        )
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_supervisor(user: CurrentUser) -> User:
    if user.role != Role.SUPERVISOR:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only supervisors can do this")
    return user
