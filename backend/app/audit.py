"""Writes to the audit log."""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent, Space, User

# Shown as the actor when nobody pressed a button, such as an alarm starting
SYSTEM = "System"


def record(
    db: Session,
    action: str,
    *,
    actor: User | None,
    space: Space,
    details: dict[str, Any] | None = None,
) -> None:
    """Add an event to the log. actor=None means the system did it by itself.

    This does not commit. The caller commits the change and its log entry
    together, so one can never be saved without the other.
    """
    db.add(
        AuditEvent(
            action=action,
            actor_id=actor.id if actor else None,
            actor_name=actor.full_name if actor else SYSTEM,
            space_id=space.id,
            space_name=space.name,
            details=details or {},
        )
    )
