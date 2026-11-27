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

    # Only the people inside right now (no exit time yet), oldest entry first
    active_entries: Mapped[list["Entry"]] = relationship(
        primaryjoin="and_(Entry.space_id == Space.id, Entry.exited_at.is_(None))",
        order_by="Entry.entered_at",
        viewonly=True,
        lazy="selectin",  # load them for all spaces in one extra query
    )

    __table_args__ = (
        CheckConstraint("max_entrants > 0", name="max_entrants"),
        CheckConstraint("check_in_minutes > 0", name="check_in_minutes"),
        CheckConstraint("o2_min < o2_max", name="o2_range"),
        # "Tank 1" and "TANK 1" count as the same name
        Index("uq_spaces_name_lower", func.lower(name), unique=True),
    )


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
