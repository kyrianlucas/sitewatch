import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.config import Settings
from app.models import User
from app.seed import seed_users


def settings_with(password):
    return Settings(seed_supervisor_password=password, seed_attendant_password=password)


def test_seed_creates_one_account_per_role(db):
    assert seed_users(db, settings_with("a-long-password")) is True

    roles = {user.username: user.role.value for user in db.scalars(select(User))}
    assert roles == {"supervisor": "supervisor", "attendant": "attendant"}


def test_seed_does_nothing_when_users_exist(db):
    seed_users(db, settings_with("a-long-password"))

    assert seed_users(db, settings_with("another-password")) is False
    assert db.scalar(select(func.count()).select_from(User)) == 2


@pytest.mark.parametrize("password", ["", "change-me"])
def test_seed_refuses_missing_or_placeholder_passwords(db, password):
    with pytest.raises(ValidationError):
        seed_users(db, settings_with(password))

    assert db.scalar(select(func.count()).select_from(User)) == 0
