"""Writes to the audit log."""

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditEvent, Space, User


def record(
    db: Session,
    action: str,
    *,
    actor: User,
    space: Space,
    details: dict[str, Any] | None = None,
) -> None:
    """Add an event to the log.

    This does not commit. The caller commits the change and its log entry
    together, so one can never be saved without the other.
    """
    db.add(
        AuditEvent(
            action=action,
            actor_id=actor.id,
            actor_name=actor.full_name,
            space_id=space.id,
            space_name=space.name,
            details=details or {},
        )
    )
