import time
from datetime import timedelta

import pytest
from sqlalchemy import func, select, update

from app.models import Alarm, AlarmKind, AuditEvent, Entry, GasReading, Space
from app.watcher import AlarmWatcher, check_all_spaces
from tests.test_live import connect
from tests.test_readings import send
from tests.test_spaces import NEW_SPACE


@pytest.fixture
def space(supervisor):
    """Tank 7 with an open permit. Limits: H2S 10, O2 19.5 to 23.5, LEL 10, CO 35."""
    space = supervisor.post("/api/spaces", json=NEW_SPACE).json()
    supervisor.post(f"/api/spaces/{space['id']}/open")
    return space


def pretend_seconds_passed(db, seconds):
    """Move every reading and entry time back, as if time had moved forward."""
    earlier = timedelta(seconds=seconds)
    db.execute(update(GasReading).values(recorded_at=GasReading.recorded_at - earlier))
    db.execute(
        update(Entry).values(
            entered_at=Entry.entered_at - earlier,
            last_check_in_at=Entry.last_check_in_at - earlier,
        )
    )
    db.commit()


def open_alarms(client, space):
    return client.get(f"/api/spaces/{space['id']}").json()["open_alarms"]


def kinds(client, space):
    return [alarm["kind"] for alarm in open_alarms(client, space)]


def logged(db, action):
    return db.scalars(select(AuditEvent).where(AuditEvent.action == action)).all()


def enter(client, space, name="Jordan Lee"):
    return client.post(f"/api/spaces/{space['id']}/entries", json={"worker_name": name})


# Gas alarms


def test_normal_air_raises_no_alarm(sensor, attendant, space):
    send(sensor, space["id"])

    assert open_alarms(attendant, space) == []


@pytest.mark.parametrize(
    ("gas", "safe", "dangerous", "kind"),
    [
        ("h2s", 9.9, 10.0, "h2s_high"),  # at the limit counts as dangerous
        ("lel", 9.9, 10.0, "lel_high"),
        ("co", 34.9, 35.0, "co_high"),
        ("o2", 19.5, 19.4, "o2_low"),  # the O2 limits are the edges of the safe range
        ("o2", 23.5, 23.6, "o2_high"),
    ],
)
def test_alarm_starts_exactly_at_the_limit(sensor, attendant, space, gas, safe, dangerous, kind):
    send(sensor, space["id"], **{gas: safe})
    assert open_alarms(attendant, space) == []

    send(sensor, space["id"], **{gas: dangerous})
    assert kinds(attendant, space) == [kind]


def test_alarm_says_what_happened(sensor, attendant, space):
    send(sensor, space["id"], h2s=15.2)

    [alarm] = open_alarms(attendant, space)
    assert alarm["message"] == "H2S high: 15.2 ppm (alarm at 10.0 ppm)"
    assert alarm["cleared_at"] is None
    assert alarm["acknowledged_at"] is None


def test_one_alarm_per_event_remembering_the_worst_level(sensor, attendant, space, db):
    for level in [12, 25.5, 18]:
        send(sensor, space["id"], h2s=level)

    [alarm] = open_alarms(attendant, space)
    assert alarm["start_level"] == 12
    assert alarm["worst_level"] == 25.5
    assert len(logged(db, "alarm_started")) == 1


def test_worst_oxygen_level_is_the_lowest_when_too_low(sensor, attendant, space):
    for level in [19, 17.2, 18]:
        send(sensor, space["id"], o2=level)

    assert open_alarms(attendant, space)[0]["worst_level"] == 17.2


def test_alarm_ends_when_the_gas_is_back_to_normal(sensor, attendant, space, db):
    send(sensor, space["id"], h2s=15)
    send(sensor, space["id"])

    [alarm] = open_alarms(attendant, space)
    assert alarm["cleared_at"] is not None  # over...
    assert alarm["acknowledged_at"] is None  # ...but still shown until someone sees it
    [cleared] = logged(db, "alarm_cleared")
    assert cleared.details["reason"] == "level back to normal"
    assert cleared.details["worst_level"] == 15
    assert cleared.actor_name == "System"


def test_a_new_event_after_the_end_is_a_new_alarm(sensor, attendant, space):
    send(sensor, space["id"], h2s=15)
    send(sensor, space["id"])
    send(sensor, space["id"], h2s=15)

    assert [a["cleared_at"] is None for a in open_alarms(attendant, space)] == [False, True]


def test_two_gases_give_two_alarms(sensor, attendant, space):
    send(sensor, space["id"], h2s=15, co=40)

    assert sorted(kinds(attendant, space)) == ["co_high", "h2s_high"]


def test_closed_permit_gives_no_alarms(supervisor, sensor, attendant):
    closed = supervisor.post("/api/spaces", json=NEW_SPACE).json()

    send(sensor, closed["id"], h2s=50)
    check_all_spaces()

    assert open_alarms(attendant, closed) == []


def test_closing_the_permit_ends_running_alarms(supervisor, sensor, attendant, space):
    send(sensor, space["id"], h2s=15)

    supervisor.post(f"/api/spaces/{space['id']}/close")

    [alarm] = open_alarms(attendant, space)
    assert alarm["cleared_at"] is not None
    assert alarm["acknowledged_at"] is None


# Acknowledging


def acknowledge(client, alarm):
    return client.post(f"/api/alarms/{alarm['id']}/acknowledge")


def test_acknowledging_a_running_alarm_keeps_it_on_screen(sensor, attendant, space, db):
    send(sensor, space["id"], h2s=15)
    [alarm] = open_alarms(attendant, space)

    response = acknowledge(attendant, alarm)

    assert response.status_code == 200
    [alarm] = response.json()["open_alarms"]
    assert alarm["acknowledged_by_name"] == "Alex"
    assert alarm["cleared_at"] is None  # the gas is still there
    assert logged(db, "alarm_acknowledged")[0].actor_name == "Alex"


def test_alarm_goes_once_over_and_acknowledged(sensor, attendant, space):
    send(sensor, space["id"], h2s=15)
    [alarm] = open_alarms(attendant, space)
    acknowledge(attendant, alarm)

    send(sensor, space["id"])

    assert open_alarms(attendant, space) == []


def test_acknowledging_after_the_end_also_works(sensor, attendant, space):
    send(sensor, space["id"], h2s=15)
    send(sensor, space["id"])
    [alarm] = open_alarms(attendant, space)

    assert acknowledge(attendant, alarm).json()["open_alarms"] == []


def test_acknowledging_twice_counts_once(sensor, attendant, supervisor, space, db):
    send(sensor, space["id"], h2s=15)
    [alarm] = open_alarms(attendant, space)

    acknowledge(attendant, alarm)
    second = acknowledge(supervisor, alarm)

    assert second.status_code == 200
    assert second.json()["open_alarms"][0]["acknowledged_by_name"] == "Alex"
    assert len(logged(db, "alarm_acknowledged")) == 1


@pytest.mark.parametrize(("alarm_id", "status"), [(999, 404), (0, 422)])
def test_acknowledging_an_unknown_alarm(attendant, alarm_id, status):
    assert acknowledge(attendant, {"id": alarm_id}).status_code == status


# Entries during an alarm


def test_no_one_may_enter_during_an_alarm(sensor, attendant, space):
    send(sensor, space["id"], h2s=15)

    response = enter(attendant, space)

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Entry to Tank 7 is blocked until its alarms are dealt with"
    )


def test_entry_stays_blocked_until_the_alarm_is_acknowledged(sensor, attendant, space):
    send(sensor, space["id"], h2s=15)
    send(sensor, space["id"])
    assert enter(attendant, space).status_code == 409  # over, but nobody has seen it

    acknowledge(attendant, open_alarms(attendant, space)[0])

    assert enter(attendant, space).status_code == 201


def test_people_can_always_come_out_during_an_alarm(sensor, attendant, space):
    [entry] = enter(attendant, space).json()["active_entries"]
    send(sensor, space["id"], h2s=15)

    assert attendant.post(f"/api/entries/{entry['id']}/exit").status_code == 200


# Lost sensor


def test_sensor_lost_after_ten_silent_seconds(sensor, attendant, space, db):
    send(sensor, space["id"])

    pretend_seconds_passed(db, 9)
    check_all_spaces()
    assert open_alarms(attendant, space) == []

    pretend_seconds_passed(db, 1)
    check_all_spaces()
    [alarm] = open_alarms(attendant, space)
    assert alarm["kind"] == "sensor_lost"
    assert alarm["message"] == "Gas monitor not responding"


def pretend_space_is_older(db, seconds):
    db.execute(update(Space).values(created_at=Space.created_at - timedelta(seconds=seconds)))
    db.commit()


def test_a_brand_new_space_gets_time_for_its_first_reading(attendant, space, db):
    check_all_spaces()
    assert open_alarms(attendant, space) == []

    pretend_space_is_older(db, 10)
    check_all_spaces()
    assert kinds(attendant, space) == ["sensor_lost"]


def test_lost_sensor_ends_when_readings_return(sensor, attendant, space, db):
    pretend_space_is_older(db, 10)
    check_all_spaces()

    send(sensor, space["id"])

    [alarm] = open_alarms(attendant, space)
    assert alarm["cleared_at"] is not None
    assert logged(db, "alarm_cleared")[0].details["reason"] == "readings are arriving again"


def test_watching_again_does_not_repeat_the_alarm(attendant, space, db):
    pretend_space_is_older(db, 10)
    check_all_spaces()
    check_all_spaces()

    assert len(logged(db, "alarm_started")) == 1


# Overdue check-ins


def test_overdue_check_in_starts_an_alarm(sensor, attendant, space, db):
    enter(attendant, space)
    send(sensor, space["id"])

    pretend_seconds_passed(db, 14 * 60 + 59)
    check_all_spaces()
    assert "check_overdue" not in kinds(attendant, space)

    pretend_seconds_passed(db, 1)
    check_all_spaces()
    overdue = [a for a in open_alarms(attendant, space) if a["kind"] == "check_overdue"]
    assert [a["message"] for a in overdue] == ["Jordan Lee: check-in overdue"]
    assert [a["worker_name"] for a in overdue] == ["Jordan Lee"]


def test_each_overdue_worker_gets_an_alarm(attendant, space, db):
    enter(attendant, space, "Jordan Lee")
    enter(attendant, space, "Casey Ng")
    pretend_seconds_passed(db, 15 * 60)

    check_all_spaces()
    check_all_spaces()

    workers = [a["worker_name"] for a in open_alarms(attendant, space)]
    assert sorted(name for name in workers if name) == ["Casey Ng", "Jordan Lee"]


@pytest.mark.parametrize(
    ("action", "reason"), [("check-in", "worker confirmed OK"), ("exit", "worker came out")]
)
def test_dealing_with_the_worker_ends_and_acknowledges_the_alarm(
    attendant, space, db, action, reason
):
    [entry] = enter(attendant, space).json()["active_entries"]
    pretend_seconds_passed(db, 15 * 60)
    check_all_spaces()

    response = attendant.post(f"/api/entries/{entry['id']}/{action}")

    assert "check_overdue" not in [a["kind"] for a in response.json()["open_alarms"]]
    [cleared] = [e for e in logged(db, "alarm_cleared") if e.details["kind"] == "check_overdue"]
    assert cleared.details["reason"] == reason
    assert cleared.actor_name == "Alex"


# Safety nets


def test_the_database_refuses_two_running_alarms_of_one_kind(sensor, space, db):
    send(sensor, space["id"], h2s=15)
    first = db.scalar(select(Alarm))
    db.add(Alarm(space_id=first.space_id, kind=AlarmKind.H2S_HIGH, started_at=first.started_at))

    with pytest.raises(Exception, match="uq_alarms_running"):
        db.commit()


def test_alarm_changes_are_pushed_live(sensor, attendant, space):
    with connect(attendant) as feed:
        feed.receive_json()  # snapshot

        send(sensor, space["id"], h2s=15)

        assert feed.receive_json()["type"] == "reading"
        message = feed.receive_json()
        assert message["type"] == "space"
        assert [a["kind"] for a in message["space"]["open_alarms"]] == ["h2s_high"]


def test_the_background_watcher_really_runs(attendant, space, db):
    pretend_space_is_older(db, 10)
    watcher = AlarmWatcher()
    watcher.start()
    try:
        # It checks every second. Give it up to 5.
        for _ in range(50):
            if db.scalar(select(func.count()).select_from(Alarm)):
                break
            time.sleep(0.1)
    finally:
        watcher.stop()

    assert kinds(attendant, space) == ["sensor_lost"]
