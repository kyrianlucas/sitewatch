"""Manage accounts. Supervisors only."""

from collections.abc import Sequence

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth import require_supervisor
from app.database import Db
from app.models import User
from app.schemas import UserCreate, UserOut
from app.security import hash_password

router = APIRouter(
    prefix="/api/users", tags=["users"], dependencies=[Depends(require_supervisor)]
)


@router.get("", response_model=list[UserOut])
def list_users(db: Db) -> Sequence[User]:
    return db.scalars(select(User).order_by(User.username)).all()


@router.post("", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(new_user: UserCreate, db: Db) -> User:
    user = User(
        username=new_user.username,
        full_name=new_user.full_name,
        password_hash=hash_password(new_user.password),
        role=new_user.role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # The database itself enforces unique usernames
        raise HTTPException(status.HTTP_409_CONFLICT, "That username is taken") from None
    return user
