"""Log in, log out, "who am I?", and change your own password."""

import math
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import delete, select

from app import audit
from app.auth import SESSION_COOKIE, CurrentUser, SessionToken, end_sessions
from app.config import get_settings
from app.database import Db
from app.live import hub
from app.models import LoginSession, User
from app.schemas import LoginRequest, PasswordChange, UserOut
from app.security import hash_password, hash_token, new_token, verify_password
from app.throttle import login_throttle

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(credentials: LoginRequest, response: Response, db: Db) -> User:
    # Checked first: during the wait even the right password is refused,
    # otherwise the guessing could simply carry on
    wait = login_throttle.seconds_to_wait(credentials.username)
    if wait:
        minutes = math.ceil(wait / 60)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Too many wrong passwords. Try again in {minutes} minute{'s' if minutes > 1 else ''}.",
            headers={"Retry-After": str(wait)},
        )

    user = db.scalar(select(User).where(User.username == credentials.username))
    if not verify_password(credentials.password, user.password_hash if user else None):
        login_throttle.failed(credentials.username)
        # The same message either way, so nobody can learn which usernames exist
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    login_throttle.succeeded(credentials.username)
    if not user.is_active:
        # Only said to someone who knows the password, so it gives nothing away
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "This account has been turned off. Ask a supervisor."
        )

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


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_my_password(
    change: PasswordChange, db: Db, user: CurrentUser, token: SessionToken = None
) -> None:
    """Change your own password. Logs you out everywhere else, but not here."""
    if not verify_password(change.current_password, user.password_hash):
        # 400, not 401: you are logged in, the form was just filled in wrongly
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Your current password is wrong")
    user.password_hash = hash_password(change.new_password)
    ended = end_sessions(db, user.id, keep=hash_token(token))
    audit.record(db, "password_changed", actor=user, space=None)
    db.commit()
    for token_hash in ended:
        hub.session_ended(token_hash)
