"""The database tables, written as Python classes."""

from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    false,
    true,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Role(StrEnum):
    ATTENDANT = "attendant"
    SUPERVISOR = "supervisor"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(30), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    # Only the scrambled version is stored, never the password itself
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            name="role",
            native_enum=False,
            create_constraint=True,
            length=20,
            # Store "supervisor" rather than "SUPERVISOR"
            values_callable=lambda roles: [role.value for role in roles],
        )
    )
    # A turned-off account cannot log in. Kept rather than deleted, because the
    # audit log and past entries still point at it.
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class LoginSession(Base):
    """One row per logged-in browser. Deleting the row logs that browser out."""

    __tablename__ = "login_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class Space(Base):
    """A confined space and its entry permit."""

    __tablename__ = "spaces"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    location: Mapped[str] = mapped_column(String(100))
    # A new permit starts closed. Someone has to decide to open it.
    is_open: Mapped[bool] = mapped_column(default=False, server_default=false())
    max_entrants: Mapped[int]
    check_in_minutes: Mapped[int]

    # Numeric stores exact values. Ordinary floats can be slightly off.
    h2s_max: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    o2_min: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    o2_max: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    lel_max: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    co_max: Mapped[Decimal] = mapped_column(Numeric(5, 1))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Goes up by one every time the row changes. The edit form sends back the
    # version it started from, so an edit made in the meantime is never overwritten.
    version: Mapped[int] = mapped_column(default=1, server_default="1")

    # Only the people inside right now (no exit time yet), oldest entry first
    active_entries: Mapped[list["Entry"]] = relationship(
        primaryjoin="and_(Entry.space_id == Space.id, Entry.exited_at.is_(None))",
        order_by="Entry.entered_at",
        viewonly=True,
        lazy="selectin",  # load them for all spaces in one extra query
    )

    # Alarms that still need attention: still happening, or not yet acknowledged
    open_alarms: Mapped[list["Alarm"]] = relationship(
        primaryjoin=(
            "and_(Alarm.space_id == Space.id,"
            " or_(Alarm.cleared_at.is_(None), Alarm.acknowledged_at.is_(None)))"
        ),
        order_by="Alarm.started_at",
        viewonly=True,
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint("max_entrants > 0", name="max_entrants"),
        CheckConstraint("check_in_minutes > 0", name="check_in_minutes"),
        CheckConstraint("o2_min < o2_max", name="o2_range"),
        # "Tank 1" and "TANK 1" count as the same name
        Index("uq_spaces_name_lower", func.lower(name), unique=True),
    )
    # SQLAlchemy adds 1 to version on every UPDATE of this row, by itself
    __mapper_args__ = {"version_id_col": version}


class AuditEvent(Base):
    """A permanent record of something that happened. Never edited or deleted."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    action: Mapped[str] = mapped_column(String(50))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    space_id: Mapped[int | None] = mapped_column(ForeignKey("spaces.id"), index=True)
    # Copies of the names, so history still reads the same after a rename
    actor_name: Mapped[str] = mapped_column(String(100))
    space_name: Mapped[str | None] = mapped_column(String(100))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class Entry(Base):
    """One visit by one worker into a space. exited_at stays empty while they are inside."""

    __tablename__ = "entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(ForeignKey("spaces.id"))
    worker_name: Mapped[str] = mapped_column(String(100))
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # When the attendant last confirmed this worker is OK
    last_check_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    exited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    entered_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    exited_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    space: Mapped[Space] = relationship()

    __table_args__ = (
        # The database itself refuses to have one person inside two places at once,
        # even if two attendants press the button at the same moment
        Index(
            "uq_entries_active_worker",
            func.lower(worker_name),
            unique=True,
            postgresql_where=exited_at.is_(None),
        ),
        Index("ix_entries_space_id", space_id),
        CheckConstraint("exited_at IS NULL OR exited_at >= entered_at", name="exit_after_entry"),
    )

    @property
    def check_due_at(self) -> datetime:
        return self.last_check_in_at + timedelta(minutes=self.space.check_in_minutes)


class GasReading(Base):
    """One set of gas levels from the monitor in a space, every 2 seconds."""

    __tablename__ = "gas_readings"

    # BigInteger, because this table grows fast (43,200 rows a day for each space)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    space_id: Mapped[int] = mapped_column(ForeignKey("spaces.id"))
    # Set by the server when the reading arrives. Sensor clocks can be wrong.
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    h2s: Mapped[Decimal] = mapped_column(Numeric(5, 1))  # hydrogen sulphide, ppm
    o2: Mapped[Decimal] = mapped_column(Numeric(5, 1))  # oxygen, % of the air
    lel: Mapped[Decimal] = mapped_column(Numeric(5, 1))  # flammable gas, % of the explosive limit
    co: Mapped[Decimal] = mapped_column(Numeric(5, 1))  # carbon monoxide, ppm

    __table_args__ = (
        # Makes "the latest reading for each space" fast
        Index("ix_gas_readings_space_id_recorded_at", space_id, recorded_at),
    )


class AlarmKind(StrEnum):
    H2S_HIGH = "h2s_high"
    O2_LOW = "o2_low"
    O2_HIGH = "o2_high"
    LEL_HIGH = "lel_high"
    CO_HIGH = "co_high"
    SENSOR_LOST = "sensor_lost"
    CHECK_OVERDUE = "check_overdue"


GAS_ALARMS = {
    AlarmKind.H2S_HIGH,
    AlarmKind.O2_LOW,
    AlarmKind.O2_HIGH,
    AlarmKind.LEL_HIGH,
    AlarmKind.CO_HIGH,
}


class Alarm(Base):
    """One alarm, from the moment it starts until it is over and acknowledged.

    - cleared_at: when the danger ended (gas back to normal, worker checked in, ...)
    - acknowledged_at: when a person said "I have seen this". Stops the sound.
    The alarm stays on screen until both are set.
    """

    __tablename__ = "alarms"

    id: Mapped[int] = mapped_column(primary_key=True)
    space_id: Mapped[int] = mapped_column(ForeignKey("spaces.id"))
    kind: Mapped[AlarmKind] = mapped_column(
        Enum(
            AlarmKind,
            name="alarm_kind",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=lambda kinds: [kind.value for kind in kinds],
        )
    )
    # Only for check-in alarms: which worker is overdue
    entry_id: Mapped[int | None] = mapped_column(ForeignKey("entries.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    # Only for gas alarms: the level that set it off, the worst level, and the limit
    start_level: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    worst_level: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    alarm_level: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))

    entry: Mapped["Entry | None"] = relationship(lazy="selectin")
    acknowledged_by: Mapped[User | None] = relationship(lazy="selectin")

    __table_args__ = (
        # Never two running alarms for the same thing. coalesce turns "no worker"
        # into 0, because the database treats every empty value as different.
        Index(
            "uq_alarms_running",
            space_id,
            kind,
            func.coalesce(entry_id, 0),
            unique=True,
            postgresql_where=cleared_at.is_(None),
        ),
        Index("ix_alarms_space_id", space_id),
        CheckConstraint("cleared_at IS NULL OR cleared_at >= started_at", name="clear_after_start"),
    )

    @property
    def worker_name(self) -> str | None:
        return self.entry.worker_name if self.entry else None

    @property
    def acknowledged_by_name(self) -> str | None:
        return self.acknowledged_by.full_name if self.acknowledged_by else None

    @property
    def message(self) -> str:
        """A sentence a person can read, such as "H2S high: 15.2 ppm (alarm at 10.0 ppm)"."""
        match self.kind:
            case AlarmKind.SENSOR_LOST:
                return "Gas monitor not responding"
            case AlarmKind.CHECK_OVERDUE:
                return f"{self.worker_name}: check-in overdue"
            case AlarmKind.O2_LOW:
                return f"O2 low: {self.start_level}% (alarm below {self.alarm_level}%)"
            case AlarmKind.O2_HIGH:
                return f"O2 high: {self.start_level}% (alarm above {self.alarm_level}%)"
        gas, unit = {
            AlarmKind.H2S_HIGH: ("H2S", " ppm"),
            AlarmKind.LEL_HIGH: ("LEL", "%"),
            AlarmKind.CO_HIGH: ("CO", " ppm"),
        }[self.kind]
        return f"{gas} high: {self.start_level}{unit} (alarm at {self.alarm_level}{unit})"
