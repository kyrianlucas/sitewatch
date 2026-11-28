"""Acknowledging alarms: "I have seen this". It stops the sound, not the danger."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app import alarms
from app.auth import get_current_user
from app.database import Db
from app.live import hub
from app.models import Alarm, Space, User
from app.schemas import RowId, SpaceOut

router = APIRouter(prefix="/api/alarms", tags=["alarms"], dependencies=[Depends(get_current_user)])

AnyUser = Annotated[User, Depends(get_current_user)]


@router.post("/{alarm_id}/acknowledge", response_model=SpaceOut)
def acknowledge_alarm(alarm_id: RowId, db: Db, user: AnyUser) -> Space:
    """Anyone logged in may acknowledge: usually the attendant at the entrance."""
    space_id = db.scalar(select(Alarm.space_id).where(Alarm.id == alarm_id))
    if space_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alarm not found")
    # Space first, then alarm: the same locking order as everywhere else
    space = db.scalar(select(Space).where(Space.id == space_id).with_for_update())
    alarm = db.scalar(select(Alarm).where(Alarm.id == alarm_id).with_for_update())

    # Pressing twice (or two people at once) is fine: only the first one counts
    if alarms.acknowledge(db, space, alarm, user, datetime.now(UTC)):
        db.commit()
        hub.space_changed(space.id)
    return space
