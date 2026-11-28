"""Works out who is making a request, and what they may do."""

import hmac
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import Db, SessionLocal
from app.models import LoginSession, Role, User
from app.security import hash_token

# A sensor key shorter than this is treated as "not set up"
SENSOR_KEY_MIN_LENGTH = 20

SESSION_COOKIE = "sitewatch_session"

SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


def user_for_session(db: Session, token_hash: str) -> User | None:
    """The user a login session belongs to, or None if it has ended or expired."""
    return db.scalar(
        select(User)
        .join(LoginSession)
        .where(
            LoginSession.token_hash == token_hash,
            LoginSession.expires_at > datetime.now(UTC),
            User.is_active,
        )
    )


def end_sessions(db: Session, user_id: int, *, keep: str | None = None) -> list[str]:
    """Log a user out everywhere (except the session `keep`). Does not commit.

    Returns the ended sessions, so the caller can close their live feeds too,
    once the change is committed.
    """
    query = select(LoginSession).where(LoginSession.user_id == user_id)
    if keep is not None:
        query = query.where(LoginSession.token_hash != keep)
    sessions = db.scalars(query).all()
    for session in sessions:
        db.delete(session)
    return [session.token_hash for session in sessions]


def session_is_valid(token_hash: str) -> bool:
    """For code that runs outside a normal request, such as the live feed."""
    with SessionLocal() as db:
        return user_for_session(db, token_hash) is not None


def get_current_user(db: Db, token: SessionToken = None) -> User:
    """Find the logged-in user, or refuse the request."""
    user = user_for_session(db, hash_token(token)) if token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_supervisor(user: CurrentUser) -> User:
    if user.role != Role.SUPERVISOR:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only supervisors can do this")
    return user


def require_sensor_key(key: Annotated[str | None, Header(alias="X-Sensor-Key")] = None) -> None:
    """Gas monitors are machines, so they prove who they are with a key, not a login."""
    expected = get_settings().sensor_api_key
    # compare_digest takes the same time whatever the key, so guessing gives no clues
    if (
        len(expected) < SENSOR_KEY_MIN_LENGTH
        or key is None
        or not hmac.compare_digest(key.encode(), expected.encode())
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong or missing sensor key")
