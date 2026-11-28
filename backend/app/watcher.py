"""The alarm watcher: a background thread that checks the clock-based alarms every second.

Gas alarms are checked when a reading arrives. But "no reading has arrived"
and "nobody has checked on this worker" can only be noticed by watching the
clock, so this thread does that.
"""

import logging
import threading
from datetime import UTC, datetime

from sqlalchemy import select

from app import alarms
from app.database import SessionLocal
from app.live import hub
from app.models import Space

logger = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 1.0


def check_all_spaces(now: datetime | None = None) -> list[int]:
    """Check every open permit once. Returns the ids of spaces whose alarms changed.

    Tests call this directly, with a pretend time.
    """
    now = now or datetime.now(UTC)
    with SessionLocal() as db:
        space_ids = db.scalars(select(Space.id).where(Space.is_open)).all()

    changed = []
    for space_id in space_ids:
        # One short transaction per space, so a lock is never held for long
        with SessionLocal() as db:
            space = db.scalar(select(Space).where(Space.id == space_id).with_for_update())
            if space is None:
                continue
            if alarms.check_timers(db, space, now):
                db.commit()
                hub.space_changed(space_id)
                changed.append(space_id)
    return changed


class AlarmWatcher:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="alarm-watcher", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        # wait() returns True as soon as stop() is called, which ends the loop
        while not self._stop.wait(CHECK_EVERY_SECONDS):
            try:
                check_all_spaces()
            except Exception:
                # Keep watching: a database blip must not stop the alarms for good
                logger.exception("Alarm check failed. Trying again in a second.")
