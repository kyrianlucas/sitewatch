"""Where the gas monitors (or the simulator) send their readings.

Monitors are machines, not people, so they use a key (X-Sensor-Key header)
instead of a login.
"""

from collections.abc import Sequence
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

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
    if db.get(Space, new_reading.space_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Space not found")
    reading = GasReading(**new_reading.model_dump(), recorded_at=datetime.now(UTC))
    db.add(reading)
    db.commit()
    hub.reading_added(reading)
    return reading
