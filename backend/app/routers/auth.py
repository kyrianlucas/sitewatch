"""Log in, log out, and "who am I?"."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import delete, select

from app.auth import SESSION_COOKIE, CurrentUser, SessionToken
from app.config import get_settings
from app.database import Db
from app.live import hub
from app.models import LoginSession, User
from app.schemas import LoginRequest, UserOut
from app.security import hash_token, new_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(credentials: LoginRequest, response: Response, db: Db) -> User:
    user = db.scalar(select(User).where(User.username == credentials.username))
    if not verify_password(credentials.password, user.password_hash if user else None):
        # The same message either way, so nobody can learn which usernames exist
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")

    settings = get_settings()
    now = datetime.now(UTC)
    lifetime = timedelta(hours=settings.session_hours)
    token = new_token()

    # Tidy up old sessions while we are here
    db.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
    db.add(
        LoginSession(token_hash=hash_token(token), user_id=user.id, expires_at=now + lifetime)
    )
    db.commit()

    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,  # page scripts cannot read it
        secure=settings.cookie_secure,  # only sent over HTTPS
        samesite="strict",  # not sent when another website triggers the request
        path="/api",
    )
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response, db: Db, token: SessionToken = None) -> None:
    if token:
        token_hash = hash_token(token)
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash))
        db.commit()
        # Close this browser's live feed too, not just its normal requests
        hub.session_ended(token_hash)
    response.delete_cookie(
        SESSION_COOKIE,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="strict",
        path="/api",
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user
