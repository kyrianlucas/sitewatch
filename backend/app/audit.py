"""Writes to the audit log.

The log is append-only: the database itself refuses to change or delete a
row (see migration 0006), so history cannot be quietly rewritten.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent, Space, User

# Shown as the actor when nobody pressed a button, such as an alarm starting
SYSTEM = "System"

# Every kind of event the log may hold. The audit page filters by these.
ACTIONS = (
    "user_created",
    "user_deactivated",
    "user_reactivated",
    "password_changed",
    "password_reset",
    "space_created",
    "space_updated",
    "permit_opened",
    "permit_closed",
    "worker_entered",
    "worker_checked_in",
    "worker_exited",
    "alarm_started",
    "alarm_acknowledged",
    "alarm_cleared",
)


def record(
    db: Session,
    action: str,
    *,
    actor: User | None,
    space: Space | None,
    details: dict[str, Any] | None = None,
) -> None:
    """Add an event to the log. actor=None means the system did it by itself.

    This does not commit. The caller commits the change and its log entry
    together, so one can never be saved without the other.
    """
    if action not in ACTIONS:
        raise ValueError(f"Unknown audit action: {action}")  # catches typos in tests
    db.add(
        AuditEvent(
            action=action,
            actor_id=actor.id if actor else None,
            actor_name=actor.full_name if actor else SYSTEM,
            space_id=space.id if space else None,
            space_name=space.name if space else None,
            details=details or {},
        )
    )
