"""Where the gas monitors (or the simulator) send their readings.

Monitors are machines, not people, so they use a key (X-Sensor-Key header)
instead of a login.
"""

from collections.abc import Sequence
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app import alarms
from app.auth import require_sensor_key
from app.database import Db
from app.live import hub
from app.models import GasReading, Space
from app.schemas import ReadingIn, ReadingOut, SensorSpace

router = APIRouter(
    prefix="/api/sensors", tags=["sensors"], dependencies=[Depends(require_sensor_key)]
)


@router.get("/spaces", response_model=list[SensorSpace])
def list_monitored_spaces(db: Db) -> Sequence[Space]:
    """Every space has a monitor, whether or not its permit is open."""
    return db.scalars(select(Space).order_by(Space.id)).all()


@router.post("/readings", response_model=ReadingOut, status_code=status.HTTP_201_CREATED)
def add_reading(new_reading: ReadingIn, db: Db) -> GasReading:
    # Locked, so the background watcher cannot change this space's alarms at the same time
    space = db.scalar(select(Space).where(Space.id == new_reading.space_id).with_for_update())
    if space is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Space not found")
    now = datetime.now(UTC)
    reading = GasReading(**new_reading.model_dump(), recorded_at=now)
    db.add(reading)
    alarms_changed = alarms.on_reading(db, space, reading, now)
    db.commit()
    hub.reading_added(reading)
    if alarms_changed:
        hub.space_changed(space.id)
    return reading
