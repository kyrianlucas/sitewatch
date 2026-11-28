"""Things done to a worker who is already inside: confirm they are OK, or record their exit.

Both send back the whole space, so the page can redraw its list of people inside.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import alarms, audit
from app.auth import get_current_user
from app.database import Db
from app.live import hub
from app.models import Entry, Space, User
from app.schemas import RowId, SpaceOut

router = APIRouter(
    prefix="/api/entries", tags=["entries"], dependencies=[Depends(get_current_user)]
)

AnyUser = Annotated[User, Depends(get_current_user)]


def _get_active_entry(db: Session, entry_id: int) -> tuple[Space, Entry]:
    """Find a worker who is still inside, and lock their space while we change things.

    The space is locked first, the same order as everywhere else, so the
    background alarm watcher never sees a half-finished change.
    """
    space_id = db.scalar(select(Entry.space_id).where(Entry.id == entry_id))
    if space_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Entry not found")
    space = db.scalar(select(Space).where(Space.id == space_id).with_for_update())
    entry = db.scalar(select(Entry).where(Entry.id == entry_id).with_for_update())
    if entry.exited_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{entry.worker_name} has already left")
    return space, entry


@router.post("/{entry_id}/check-in", response_model=SpaceOut)
def confirm_ok(entry_id: RowId, db: Db, user: AnyUser) -> Space:
    """The attendant confirms the worker is OK. This restarts their check-in timer."""
    space, entry = _get_active_entry(db, entry_id)
    now = datetime.now(UTC)
    entry.last_check_in_at = now
    audit.record(
        db,
        "worker_checked_in",
        actor=user,
        space=space,
        details={"entry_id": entry.id, "worker_name": entry.worker_name},
    )
    alarms.on_worker_handled(db, space, entry, user, now, "worker confirmed OK")
    db.commit()
    hub.space_changed(space.id)
    return space


@router.post("/{entry_id}/exit", response_model=SpaceOut)
def record_exit(entry_id: RowId, db: Db, user: AnyUser) -> Space:
    """Record a worker coming out. Always allowed, even when the permit is closed or alarming."""
    space, entry = _get_active_entry(db, entry_id)
    now = datetime.now(UTC)
    entry.exited_at = now
    entry.exited_by_id = user.id
    minutes_inside = int((now - entry.entered_at).total_seconds() // 60)
    audit.record(
        db,
        "worker_exited",
        actor=user,
        space=space,
        details={
            "entry_id": entry.id,
            "worker_name": entry.worker_name,
            "minutes_inside": minutes_inside,
        },
    )
    alarms.on_worker_handled(db, space, entry, user, now, "worker came out")
    db.commit()
    hub.space_changed(space.id)
    return space
