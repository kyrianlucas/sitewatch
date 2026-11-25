"""Create the first two accounts when the database has no users yet."""

import sys

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import SessionLocal
from app.models import Role, User
from app.schemas import UserCreate
from app.security import hash_password


def seed_users(db: Session, settings: Settings) -> bool:
    """Return True if the accounts were created."""
    if db.scalar(select(User.id).limit(1)) is not None:
        return False

    first_accounts = [
        (Role.SUPERVISOR, "Site Supervisor", settings.seed_supervisor_password),
        (Role.ATTENDANT, "Safety Attendant", settings.seed_attendant_password),
    ]
    for role, full_name, password in first_accounts:
        # UserCreate applies the same rules as accounts made in the app
        new_user = UserCreate(
            username=role.value, full_name=full_name, password=password, role=role
        )
        db.add(
            User(
                username=new_user.username,
                full_name=new_user.full_name,
                password_hash=hash_password(new_user.password),
                role=new_user.role,
            )
        )
    db.commit()
    return True


def main() -> None:
    with SessionLocal() as db:
        try:
            created = seed_users(db, get_settings())
        except ValidationError:
            # The original error would print the password, so replace it
            sys.exit(
                "Set SEED_SUPERVISOR_PASSWORD and SEED_ATTENDANT_PASSWORD in .env "
                "to passwords of 10 to 128 characters."
            )
    print("Created the first accounts." if created else "Accounts already exist.")


if __name__ == "__main__":
    main()
