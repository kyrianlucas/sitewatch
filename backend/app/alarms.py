"""The alarm rules: when an alarm starts, when it ends, and who has seen it.

Every function here expects the caller to have locked the space's row first,
and to commit afterwards. The lock stops two threads (say, a new reading and
the background watcher) from starting the same alarm at the same moment.

Alarms only run while a space's permit is open. Readings still arrive for
closed spaces, and the page still colours dangerous levels, but nothing sounds.
"""

import operator
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.models import GAS_ALARMS, Alarm, AlarmKind, Entry, GasReading, Space, User

# A monitor sends every 2 seconds, so 10 seconds of silence means it has stopped
SENSOR_LOST_AFTER = timedelta(seconds=10)


@dataclass(frozen=True)
class GasRule:
    kind: AlarmKind
    gas: str  # name of the reading's field, such as "h2s"
    limit: str  # name of the space's field, such as "h2s_max"
    is_dangerous: Callable[[Decimal, Decimal], bool]  # (level, limit) -> alarm?
    worse: Callable[[Decimal, Decimal], Decimal]  # which of two levels is worse


GAS_RULES = [
    # Toxic and flammable gases: alarm at the limit or above (the usual monitor setting)
    GasRule(AlarmKind.H2S_HIGH, "h2s", "h2s_max", operator.ge, max),
    GasRule(AlarmKind.LEL_HIGH, "lel", "lel_max", operator.ge, max),
    GasRule(AlarmKind.CO_HIGH, "co", "co_max", operator.ge, max),
    # Oxygen: the limits are the edges of the safe range, so alarm outside them.
    # Too much oxygen matters too: it makes fires far more likely.
    GasRule(AlarmKind.O2_LOW, "o2", "o2_min", operator.lt, min),
    GasRule(AlarmKind.O2_HIGH, "o2", "o2_max", operator.gt, max),
]
assert {rule.kind for rule in GAS_RULES} == GAS_ALARMS


def _running(db: Session, space: Space) -> list[Alarm]:
    """Alarms in this space that have not ended yet."""
    return list(
        db.scalars(select(Alarm).where(Alarm.space_id == space.id, Alarm.cleared_at.is_(None)))
    )


def _details(alarm: Alarm, **extra) -> dict:
    details = {"alarm_id": alarm.id, "kind": alarm.kind.value, "message": alarm.message}
    if alarm.worker_name:
        details["worker_name"] = alarm.worker_name
    return details | extra


def _start(db: Session, space: Space, kind: AlarmKind, now: datetime, **fields) -> Alarm:
    alarm = Alarm(space_id=space.id, kind=kind, started_at=now, **fields)
    db.add(alarm)
    db.flush()  # gives the alarm its id, for the log
    audit.record(db, "alarm_started", actor=None, space=space, details=_details(alarm))
    return alarm


def _clear(
    db: Session, space: Space, alarm: Alarm, now: datetime, reason: str, by: User | None = None
) -> None:
    alarm.cleared_at = now
    extra = {"reason": reason, "seconds": int((now - alarm.started_at).total_seconds())}
    if alarm.worst_level is not None:
        extra["worst_level"] = float(alarm.worst_level)
    audit.record(db, "alarm_cleared", actor=by, space=space, details=_details(alarm, **extra))


def acknowledge(db: Session, space: Space, alarm: Alarm, user: User, now: datetime) -> bool:
    """Someone has seen the alarm. Stops the sound, but does not end the danger.

    Returns False if it was already acknowledged, so nothing changed.
    """
    if alarm.acknowledged_at is not None:
        return False
    alarm.acknowledged_at = now
    alarm.acknowledged_by_id = user.id
    alarm.acknowledged_by = user
    audit.record(db, "alarm_acknowledged", actor=user, space=space, details=_details(alarm))
    return True


# Called when things happen


def on_reading(db: Session, space: Space, reading: GasReading, now: datetime) -> bool:
    """Check a new reading against the space's limits. Returns True if any alarm changed."""
    changed = False
    running = {alarm.kind: alarm for alarm in _running(db, space)}

    lost = running.get(AlarmKind.SENSOR_LOST)
    if lost:
        _clear(db, space, lost, now, "readings are arriving again")
        changed = True

    if not space.is_open:
        return changed

    for rule in GAS_RULES:
        level: Decimal = getattr(reading, rule.gas)
        limit: Decimal = getattr(space, rule.limit)
        alarm = running.get(rule.kind)
        if rule.is_dangerous(level, limit):
            if alarm is None:
                _start(
                    db, space, rule.kind, now,
                    start_level=level, worst_level=level, alarm_level=limit,
                )
                changed = True
            elif rule.worse(level, alarm.worst_level) != alarm.worst_level:
                alarm.worst_level = level  # remember the worst, for the log
                changed = True
        elif alarm is not None:
            _clear(db, space, alarm, now, "level back to normal")
            changed = True
    return changed


def check_timers(db: Session, space: Space, now: datetime) -> bool:
    """Run every second by the watcher: lost sensors and overdue check-ins."""
    if not space.is_open:
        return False
    changed = False
    running = _running(db, space)

    # Lost sensor
    last_reading_at = db.scalar(
        select(func.max(GasReading.recorded_at)).where(GasReading.space_id == space.id)
    )
    # A brand-new space has had no time to send a reading, so count from its creation
    silent_since = last_reading_at or space.created_at
    silent = now - silent_since >= SENSOR_LOST_AFTER
    lost = next((a for a in running if a.kind == AlarmKind.SENSOR_LOST), None)
    if silent and lost is None:
        _start(db, space, AlarmKind.SENSOR_LOST, now)
        changed = True

    # Overdue check-ins. Clearing them is done by on_check_in and on_exit.
    overdue_alarms = {a.entry_id for a in running if a.kind == AlarmKind.CHECK_OVERDUE}
    for entry in space.active_entries:
        if now >= entry.check_due_at and entry.id not in overdue_alarms:
            _start(db, space, AlarmKind.CHECK_OVERDUE, now, entry_id=entry.id, entry=entry)
            changed = True
    return changed


def on_worker_handled(
    db: Session, space: Space, entry: Entry, user: User, now: datetime, reason: str
) -> bool:
    """The attendant confirmed the worker is OK, or recorded their exit.

    That person has clearly dealt with it, so this also counts as acknowledging.
    """
    changed = False
    for alarm in _running(db, space):
        if alarm.kind == AlarmKind.CHECK_OVERDUE and alarm.entry_id == entry.id:
            _clear(db, space, alarm, now, reason, by=user)
            acknowledge(db, space, alarm, user, now)
            changed = True
    return changed


def on_permit_closed(db: Session, space: Space, user: User, now: datetime) -> None:
    """Nobody can be inside, so end every running alarm. Unacknowledged ones stay on screen."""
    for alarm in _running(db, space):
        _clear(db, space, alarm, now, "permit closed", by=user)


def blocks_entry(space: Space) -> bool:
    """No new entries while any alarm needs attention. Exits are always allowed."""
    return bool(space.open_alarms)

