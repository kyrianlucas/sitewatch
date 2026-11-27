from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.models import AuditEvent, Entry
from tests.test_spaces import NEW_SPACE


@pytest.fixture
def open_space(supervisor):
    """A space with an open permit, room for 2, and a 15 minute check-in interval."""
    space = supervisor.post("/api/spaces", json=NEW_SPACE).json()
    supervisor.post(f"/api/spaces/{space['id']}/open")
    return space


def enter(client, space, name):
    return client.post(f"/api/spaces/{space['id']}/entries", json={"worker_name": name})


def inside(response):
    return [entry["worker_name"] for entry in response.json()["active_entries"]]


def entry_id(client, space, name):
    entries = client.get(f"/api/spaces/{space['id']}").json()["active_entries"]
    return next(entry["id"] for entry in entries if entry["worker_name"] == name)


def actions(db):
    return [event.action for event in db.scalars(select(AuditEvent).order_by(AuditEvent.id))]


def pretend_minutes_passed(db, minutes):
    """Move every timestamp back, as if time had moved forward."""
    earlier = timedelta(minutes=minutes)
    db.execute(
        update(Entry).values(
            entered_at=Entry.entered_at - earlier,
            last_check_in_at=Entry.last_check_in_at - earlier,
        )
    )
    db.commit()


# Going in


def test_attendant_can_record_an_entry(attendant, open_space):
    response = enter(attendant, open_space, "Jordan Lee")

    assert response.status_code == 201
    [entry] = response.json()["active_entries"]
    assert entry["worker_name"] == "Jordan Lee"
    assert entry["overdue"] is False


def test_live_count_shows_everyone_inside_in_entry_order(attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")
    enter(attendant, open_space, "Casey Ng")

    [space] = attendant.get("/api/spaces").json()

    names = [entry["worker_name"] for entry in space["active_entries"]]
    assert names == ["Jordan Lee", "Casey Ng"]


def test_names_are_tidied(attendant, open_space):
    response = enter(attendant, open_space, "  Jordan  \n  Lee ")

    assert inside(response) == ["Jordan Lee"]


@pytest.mark.parametrize("bad_name", ["", "   ", "bell\x07", "nul\x00", "x" * 101])
def test_bad_names_are_rejected(attendant, open_space, bad_name):
    assert enter(attendant, open_space, bad_name).status_code == 422


def test_cannot_enter_when_the_permit_is_closed(supervisor, attendant):
    closed_space = supervisor.post("/api/spaces", json=NEW_SPACE).json()

    response = enter(attendant, closed_space, "Jordan Lee")

    assert response.status_code == 409
    assert "closed" in response.json()["detail"]


def test_cannot_enter_when_the_space_is_full(attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")
    enter(attendant, open_space, "Casey Ng")

    response = enter(attendant, open_space, "Riley Park")

    assert response.status_code == 409
    assert "full" in response.json()["detail"]


def test_a_place_frees_up_when_someone_leaves(attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")
    enter(attendant, open_space, "Casey Ng")
    attendant.post(f"/api/entries/{entry_id(attendant, open_space, 'Casey Ng')}/exit")

    assert enter(attendant, open_space, "Riley Park").status_code == 201


def test_one_person_cannot_be_in_two_spaces(supervisor, attendant, open_space):
    other = supervisor.post("/api/spaces", json=NEW_SPACE | {"name": "Tank 8"}).json()
    supervisor.post(f"/api/spaces/{other['id']}/open")
    enter(attendant, open_space, "Jordan Lee")

    response = enter(attendant, other, "JORDAN LEE")

    assert response.status_code == 409
    assert response.json()["detail"] == "Jordan Lee is already inside Tank 7"


def test_the_database_also_refuses_one_person_in_two_places(open_space, attendant, db):
    """The last line of defence, if two requests arrive at the same moment."""
    enter(attendant, open_space, "Jordan Lee")
    first = db.scalar(select(Entry))
    duplicate = Entry(
        space_id=first.space_id,
        worker_name="jordan lee",
        entered_at=first.entered_at,
        last_check_in_at=first.entered_at,
        entered_by_id=first.entered_by_id,
    )
    db.add(duplicate)

    with pytest.raises(Exception, match="uq_entries_active_worker"):
        db.commit()


def test_a_person_can_go_back_in_after_leaving(attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")
    attendant.post(f"/api/entries/{entry_id(attendant, open_space, 'Jordan Lee')}/exit")

    assert enter(attendant, open_space, "Jordan Lee").status_code == 201


def test_unknown_space_is_not_found(attendant):
    assert enter(attendant, {"id": 999}, "Jordan Lee").status_code == 404


# Coming out


def test_exit_removes_the_worker_from_the_count(attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")

    response = attendant.post(f"/api/entries/{entry_id(attendant, open_space, 'Jordan Lee')}/exit")

    assert response.status_code == 200
    assert inside(response) == []


def test_exit_twice_is_refused(attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")
    url = f"/api/entries/{entry_id(attendant, open_space, 'Jordan Lee')}/exit"
    attendant.post(url)

    response = attendant.post(url)

    assert response.status_code == 409
    assert response.json()["detail"] == "Jordan Lee has already left"


@pytest.mark.parametrize("action", ["exit", "check-in"])
@pytest.mark.parametrize(("entry", "status"), [("999", 404), ("0", 422), ("abc", 422)])
def test_unknown_entries(attendant, action, entry, status):
    assert attendant.post(f"/api/entries/{entry}/{action}").status_code == status


# Closing the permit


def test_permit_cannot_close_while_someone_is_inside(supervisor, attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")

    response = supervisor.post(f"/api/spaces/{open_space['id']}/close")

    assert response.status_code == 409
    assert response.json()["detail"] == "1 person is still inside Tank 7. Record their exit first."
    assert supervisor.get(f"/api/spaces/{open_space['id']}").json()["is_open"] is True


def test_permit_can_close_once_everyone_is_out(supervisor, attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")
    attendant.post(f"/api/entries/{entry_id(attendant, open_space, 'Jordan Lee')}/exit")

    assert supervisor.post(f"/api/spaces/{open_space['id']}/close").json()["is_open"] is False


# Check-in timer


def test_check_is_due_one_interval_after_entry(attendant, open_space):
    [entry] = enter(attendant, open_space, "Jordan Lee").json()["active_entries"]

    entered = datetime.fromisoformat(entry["entered_at"])
    due = datetime.fromisoformat(entry["check_due_at"])
    assert due - entered == timedelta(minutes=15)


def test_worker_is_overdue_after_the_interval(attendant, open_space, db):
    enter(attendant, open_space, "Jordan Lee")
    pretend_minutes_passed(db, 15)

    [entry] = attendant.get(f"/api/spaces/{open_space['id']}").json()["active_entries"]

    assert entry["overdue"] is True


def test_worker_is_not_overdue_just_before_the_interval(attendant, open_space, db):
    enter(attendant, open_space, "Jordan Lee")
    pretend_minutes_passed(db, 14)

    [entry] = attendant.get(f"/api/spaces/{open_space['id']}").json()["active_entries"]

    assert entry["overdue"] is False


def test_confirming_ok_restarts_the_timer(attendant, open_space, db):
    enter(attendant, open_space, "Jordan Lee")
    pretend_minutes_passed(db, 20)

    response = attendant.post(
        f"/api/entries/{entry_id(attendant, open_space, 'Jordan Lee')}/check-in"
    )

    [entry] = response.json()["active_entries"]
    assert entry["overdue"] is False
    assert entry["entered_at"] != entry["last_check_in_at"]


def test_cannot_confirm_ok_for_someone_who_left(attendant, open_space):
    enter(attendant, open_space, "Jordan Lee")
    entry = entry_id(attendant, open_space, "Jordan Lee")
    attendant.post(f"/api/entries/{entry}/exit")

    assert attendant.post(f"/api/entries/{entry}/check-in").status_code == 409


def test_a_shorter_interval_applies_straight_away(supervisor, attendant, open_space, db):
    enter(attendant, open_space, "Jordan Lee")
    pretend_minutes_passed(db, 6)

    supervisor.put(f"/api/spaces/{open_space['id']}", json=NEW_SPACE | {"check_in_minutes": 5})

    [entry] = attendant.get(f"/api/spaces/{open_space['id']}").json()["active_entries"]
    assert entry["overdue"] is True


# Audit log


def test_entries_checks_and_exits_are_logged(attendant, open_space, db):
    enter(attendant, open_space, "Jordan Lee")
    entry = entry_id(attendant, open_space, "Jordan Lee")
    attendant.post(f"/api/entries/{entry}/check-in")
    attendant.post(f"/api/entries/{entry}/exit")

    assert actions(db)[-3:] == ["worker_entered", "worker_checked_in", "worker_exited"]
    exit_event = db.scalar(select(AuditEvent).order_by(AuditEvent.id.desc()))
    assert exit_event.actor_name == "Alex"
    assert exit_event.details["worker_name"] == "Jordan Lee"
    assert exit_event.details["minutes_inside"] == 0


def test_refused_entries_are_not_logged(attendant, open_space, db):
    before = actions(db)
    enter(attendant, open_space, "")
    enter(attendant, {"id": 999}, "Jordan Lee")

    assert actions(db) == before
