"""The shape of the data that goes in and out of the API."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.models import Role


def _normalise_username(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


Username = Annotated[
    str,
    BeforeValidator(_normalise_username),
    Field(min_length=3, max_length=30, pattern=r"^[a-z0-9._-]+$"),
]
# Visible text only: the pattern rejects control characters such as line breaks
Name = Annotated[
    str,
    BeforeValidator(_strip),
    Field(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$"),
]
# The upper limit stops someone sending a huge password to slow the server down
NewPassword = Annotated[str, Field(min_length=10, max_length=128)]


class LoginRequest(BaseModel):
    username: Username
    password: str = Field(min_length=1, max_length=128)


class UserCreate(BaseModel):
    username: Username
    full_name: Name
    password: NewPassword
    role: Role


class UserOut(BaseModel):
    """What we show about a user. Note there is no password here."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: Role
    created_at: datetime
