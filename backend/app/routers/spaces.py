"""Confined spaces and their permits.

Everyone logged in can look. Only supervisors can change anything.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import alarms, audit
from app.auth import get_current_user, require_supervisor
from app.database import Db
from app.limits import LIMIT_RULES, LimitRule
from app.live import hub
from app.models import Entry, Space, User
from app.schemas import EntryIn, RowId, SpaceIn, SpaceOut, SpaceUpdate

router = APIRouter(
    prefix="/api/spaces", tags=["spaces"], dependencies=[Depends(get_current_user)]
)

Supervisor = Annotated[User, Depends(require_supervisor)]
AnyUser = Annotated[User, Depends(get_current_user)]


def _get_space(db: Session, space_id: int, *, lock: bool = False) -> Space:
    """Find a space. With lock=True, others must wait until we finish changing it."""
    query = select(Space).where(Space.id == space_id)
    if lock:
        query = query.with_for_update()
    space = db.scalar(query)
    if space is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Space not found")
    return space


def _name_taken() -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, "A space with that name already exists")


# This must come before "/{space_id}", or "limits" would be read as an id
@router.get("/limits")
def get_limit_rules() -> dict[str, LimitRule]:
    """The default and allowed values, so the form and the API always agree."""
    return LIMIT_RULES


@router.get("", response_model=list[SpaceOut])
def list_spaces(db: Db) -> Sequence[Space]:
    return db.scalars(select(Space).order_by(Space.name)).all()


@router.get("/{space_id}", response_model=SpaceOut)
def get_space(space_id: RowId, db: Db) -> Space:
    return _get_space(db, space_id)


@router.post("", response_model=SpaceOut, status_code=status.HTTP_201_CREATED)
def create_space(new_space: SpaceIn, db: Db, user: Supervisor) -> Space:
    space = Space(**new_space.model_dump())
    db.add(space)
    try:
        db.flush()  # sends the new row to the database, which gives it an id
    except IntegrityError:
        raise _name_taken() from None
    audit.record(
        db,
        "space_created",
        actor=user,
        space=space,
        details=new_space.model_dump(mode="json"),
    )
    db.commit()
    hub.space_changed(space.id)
    return space


@router.put("/{space_id}", response_model=SpaceOut)
def update_space(space_id: RowId, changes: SpaceUpdate, db: Db, user: Supervisor) -> Space:
    space = _get_space(db, space_id, lock=True)
    if changes.version != space.version:
        # Someone saved a change (or opened the permit) after this form was opened.
        # Saving now would quietly undo their change.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{space.name} was changed by someone else while you were editing. "
            "Cancel, then open the form again to see the latest values.",
        )

    new_values = changes.model_dump(exclude={"version"})
    readable = changes.model_dump(mode="json", exclude={"version"})
    changed = {}
    for field, new_value in new_values.items():
        old_value = getattr(space, field)
        if old_value != new_value:
            changed[field] = {
                "from": old_value if isinstance(old_value, (str, int)) else float(old_value),
                "to": readable[field],
            }
            setattr(space, field, new_value)

    if changed:
        try:
            db.flush()
        except IntegrityError:
            raise _name_taken() from None
        audit.record(db, "space_updated", actor=user, space=space, details=changed)
        db.commit()
        hub.space_changed(space.id)
    return space


def _set_open(db: Session, space_id: int, user: User, *, is_open: bool) -> Space:
    space = _get_space(db, space_id, lock=True)
    if not is_open and space.active_entries:
        count = len(space.active_entries)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{count} {'person is' if count == 1 else 'people are'} still inside "
            f"{space.name}. Record their exit first.",
        )
    # Pressing the button twice must not log the event twice
    if space.is_open != is_open:
        space.is_open = is_open
        action = "permit_opened" if is_open else "permit_closed"
        audit.record(db, action, actor=user, space=space)
        if not is_open:
            alarms.on_permit_closed(db, space, user, datetime.now(UTC))
        db.commit()
        hub.space_changed(space.id)
    return space


@router.post("/{space_id}/open", response_model=SpaceOut)
def open_permit(space_id: RowId, db: Db, user: Supervisor) -> Space:
    return _set_open(db, space_id, user, is_open=True)


@router.post("/{space_id}/close", response_model=SpaceOut)
def close_permit(space_id: RowId, db: Db, user: Supervisor) -> Space:
    return _set_open(db, space_id, user, is_open=False)


@router.post("/{space_id}/entries", response_model=SpaceOut, status_code=status.HTTP_201_CREATED)
def enter_space(space_id: RowId, new_entry: EntryIn, db: Db, user: AnyUser) -> Space:
    """Record a worker going in. Sends back the space with the updated list of people inside."""
    # The lock makes a second attendant wait, so two people cannot both take the last place
    space = _get_space(db, space_id, lock=True)
    name = new_entry.worker_name

    if not space.is_open:
        raise HTTPException(status.HTTP_409_CONFLICT, f"The permit for {space.name} is closed")
    if alarms.blocks_entry(space):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Entry to {space.name} is blocked until its alarms are dealt with",
        )
    if len(space.active_entries) >= space.max_entrants:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{space.name} is full ({space.max_entrants} people maximum)",
        )
    already_inside = db.scalar(
        select(Entry).where(
            func.lower(Entry.worker_name) == name.lower(), Entry.exited_at.is_(None)
        )
    )
    if already_inside:
        raise _already_inside(already_inside.worker_name, already_inside.space.name)

    now = datetime.now(UTC)
    entry = Entry(
        space=space,
        worker_name=name,
        entered_at=now,
        last_check_in_at=now,
        entered_by_id=user.id,
    )
    db.add(entry)
    try:
        db.flush()
    except IntegrityError:
        # Someone entered the same name in another space at this very moment
        raise _already_inside(name, "another space") from None
    audit.record(
        db,
        "worker_entered",
        actor=user,
        space=space,
        details={"entry_id": entry.id, "worker_name": name},
    )
    db.commit()
    hub.space_changed(space.id)
    return space


def _already_inside(name: str, place: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, f"{name} is already inside {place}")
