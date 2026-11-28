"""Manage accounts. Supervisors only.

Accounts are turned off rather than deleted, because the audit log and past
entries still need to say who did what.
"""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import audit
from app.auth import end_sessions, require_supervisor
from app.database import Db
from app.live import hub
from app.models import User
from app.schemas import PasswordReset, RowId, UserCreate, UserOut
from app.security import hash_password

router = APIRouter(
    prefix="/api/users", tags=["users"], dependencies=[Depends(require_supervisor)]
)

Supervisor = Annotated[User, Depends(require_supervisor)]


@router.get("", response_model=list[UserOut])
def list_users(db: Db) -> Sequence[User]:
    return db.scalars(select(User).order_by(User.username)).all()


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(new_user: UserCreate, db: Db, supervisor: Supervisor) -> User:
    user = User(
        username=new_user.username,
        full_name=new_user.full_name,
        password_hash=hash_password(new_user.password),
        role=new_user.role,
    )
    db.add(user)
    try:
        db.flush()  # gives the new user an id, for the log
    except IntegrityError:
        # The database itself enforces unique usernames
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is taken") from None
    # New accounts matter for security, so log who made which one (never the password)
    audit.record(
        db,
        "user_created",
        actor=supervisor,
        space=None,
        details={"username": user.username, "full_name": user.full_name, "role": user.role.value},
    )
    db.commit()
    return user


def _other_user(db: Db, user_id: int, supervisor: User) -> User:
    """Find an account to change. Your own is refused, so nobody locks themselves out."""
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == supervisor.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "You cannot do this to your own account. Use Change password instead.",
        )
    return user


def _commit_and_log_out(db: Db, ended: list[str]) -> None:
    db.commit()
    # Close their open pages' live feeds too, now the change is saved
    for token_hash in ended:
        hub.session_ended(token_hash)


@router.post("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(user_id: RowId, reset: PasswordReset, db: Db, supervisor: Supervisor) -> None:
    """For someone who forgot their password. Logs them out everywhere."""
    user = _other_user(db, user_id, supervisor)
    user.password_hash = hash_password(reset.new_password)
    ended = end_sessions(db, user.id)
    audit.record(
        db, "password_reset", actor=supervisor, space=None, details={"username": user.username}
    )
    _commit_and_log_out(db, ended)


@router.post("/{user_id}/deactivate", response_model=UserOut)
def deactivate(user_id: RowId, db: Db, supervisor: Supervisor) -> User:
    """Turn an account off, for someone who has left. It stays in the history."""
    user = _other_user(db, user_id, supervisor)
    ended = []
    if user.is_active:
        user.is_active = False
        ended = end_sessions(db, user.id)
        audit.record(
            db,
            "user_deactivated",
            actor=supervisor,
            space=None,
            details={"username": user.username},
        )
    _commit_and_log_out(db, ended)
    return user


@router.post("/{user_id}/reactivate", response_model=UserOut)
def reactivate(user_id: RowId, db: Db, supervisor: Supervisor) -> User:
    user = _other_user(db, user_id, supervisor)
    if not user.is_active:
        user.is_active = True
        audit.record(
            db,
            "user_reactivated",
            actor=supervisor,
            space=None,
            details={"username": user.username},
        )
        db.commit()
    return user
