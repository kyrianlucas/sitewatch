"""The shape of the data that goes in and out of the API."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from fastapi import Path
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    computed_field,
)

from app.limits import LIMIT_RULES, exact
from app.models import AlarmKind, Role


def _normalise_username(value: object) -> object:
    return value.strip().lower() if isinstance(value, str) else value


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _tidy_spaces(value: object) -> object:
    """Turn "  Jordan   Lee " into "Jordan Lee"."""
    return " ".join(value.split()) if isinstance(value, str) else value


# An id in a web address, like the 7 in /api/spaces/7. The upper limit is the
# largest number the database column can hold.
RowId = Annotated[int, Path(ge=1, le=2_147_483_647)]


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
    is_active: bool
    created_at: datetime


class PasswordChange(BaseModel):
    """Changing your own password: prove it is you with the current one."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: NewPassword


class PasswordReset(BaseModel):
    """A supervisor setting a new password for someone who forgot theirs."""

    new_password: NewPassword


def _whole_number(field: str):
    rule = LIMIT_RULES[field]
    # strict: accept 5, but not "5" or true
    return Field(strict=True, ge=int(rule.lowest), le=int(rule.highest))


def _gas_limit(field: str):
    rule = LIMIT_RULES[field]
    # One decimal place, because extra digits would be rounded when stored
    return Field(ge=exact(rule.lowest), le=exact(rule.highest), decimal_places=1)


# Exact inside Python, but sent to the browser as an ordinary number
GasLevel = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class SpaceIn(BaseModel):
    """Details needed to create or edit a space. Every limit must be stated."""

    name: Name
    location: Name
    max_entrants: Annotated[int, _whole_number("max_entrants")]
    check_in_minutes: Annotated[int, _whole_number("check_in_minutes")]
    h2s_max: Annotated[GasLevel, _gas_limit("h2s_max")]
    o2_min: Annotated[GasLevel, _gas_limit("o2_min")]
    o2_max: Annotated[GasLevel, _gas_limit("o2_max")]
    lel_max: Annotated[GasLevel, _gas_limit("lel_max")]
    co_max: Annotated[GasLevel, _gas_limit("co_max")]


class SpaceUpdate(SpaceIn):
    """An edit also says which version of the space it started from."""

    version: int = Field(strict=True, ge=1)


class EntryIn(BaseModel):
    worker_name: Annotated[
        str,
        BeforeValidator(_tidy_spaces),
        Field(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f\x7f]+$"),
    ]


class EntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    worker_name: str
    entered_at: datetime
    last_check_in_at: datetime
    check_due_at: datetime

    @computed_field
    @property
    def overdue(self) -> bool:
        """True once the attendant has gone too long without confirming they are OK."""
        return datetime.now(UTC) >= self.check_due_at


class AlarmOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: AlarmKind
    message: str
    worker_name: str | None
    started_at: datetime
    cleared_at: datetime | None  # None while the danger is still there
    acknowledged_at: datetime | None  # None while the alarm should still sound
    acknowledged_by_name: str | None
    start_level: GasLevel | None
    worst_level: GasLevel | None
    alarm_level: GasLevel | None


class SpaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    location: str
    is_open: bool
    max_entrants: int
    check_in_minutes: int
    h2s_max: GasLevel
    o2_min: GasLevel
    o2_max: GasLevel
    lel_max: GasLevel
    co_max: GasLevel
    created_at: datetime
    version: int
    active_entries: list[EntryOut]
    # Alarms still happening, or over but not yet acknowledged
    open_alarms: list[AlarmOut]


def _sensor_value(highest: int):
    # 0 up to the top of a typical four-gas monitor's range, one decimal place
    return Field(ge=0, le=highest, decimal_places=1, allow_inf_nan=False)


class ReadingIn(BaseModel):
    """What a gas monitor sends. The server adds the time itself."""

    space_id: int = Field(ge=1, le=2_147_483_647)
    h2s: Annotated[Decimal, _sensor_value(500)]  # ppm
    o2: Annotated[Decimal, _sensor_value(30)]  # % of the air
    lel: Annotated[Decimal, _sensor_value(100)]  # % of the lower explosive limit
    co: Annotated[Decimal, _sensor_value(2000)]  # ppm


class ReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    space_id: int
    recorded_at: datetime
    h2s: GasLevel
    o2: GasLevel
    lel: GasLevel
    co: GasLevel


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    action: str
    actor_name: str
    space_id: int | None
    space_name: str | None
    details: dict[str, Any]


class AuditPage(BaseModel):
    events: list[AuditEventOut]
    # Pass this as before_id to get the next (older) page. None means no more.
    next_before_id: int | None


class SensorSpace(BaseModel):
    """The little a gas monitor needs to know about a space."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
