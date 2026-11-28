import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select, text, update

from app import audit
from app.models import AuditEvent
from tests.conftest import TEST_PASSWORD
from tests.test_spaces import NEW_SPACE


@pytest.fixture
def tank(supervisor):
    """Tank 7, with its permit opened and Jordan Lee inside: 3 events."""
    space = supervisor.post("/api/spaces", json=NEW_SPACE).json()
    supervisor.post(f"/api/spaces/{space['id']}/open")
    supervisor.post(f"/api/spaces/{space['id']}/entries", json={"worker_name": "Jordan Lee"})
    return space


def actions(response):
    return [event["action"] for event in response.json()["events"]]


def add_events(db, count, **fields):
    """Write events straight into the database, for tests that need a lot of them."""
    db.add_all(
        AuditEvent(action="permit_opened", actor_name="Sam", details={}, **fields)
        for _ in range(count)
    )
    db.commit()


# Who may read it


def test_attendants_cannot_read_the_log(attendant):
    assert attendant.get("/api/audit").status_code == 403
    assert attendant.get("/api/audit/export.csv").status_code == 403


def test_newest_events_come_first(supervisor, tank):
    response = supervisor.get("/api/audit")

    assert response.status_code == 200
    assert actions(response) == ["worker_entered", "permit_opened", "space_created"]
    newest = response.json()["events"][0]
    assert newest["actor_name"] == "Sam"
    assert newest["space_name"] == "Tank 7"
    assert newest["details"]["worker_name"] == "Jordan Lee"


def test_new_accounts_are_logged_without_the_password(supervisor):
    supervisor.post(
        "/api/users",
        json={"username": "casey", "full_name": "Casey Ng", "password": TEST_PASSWORD,
              "role": "attendant"},
    )

    [event] = supervisor.get("/api/audit").json()["events"]
    assert event["action"] == "user_created"
    assert event["space_name"] is None
    assert event["details"] == {"username": "casey", "full_name": "Casey Ng", "role": "attendant"}
    assert TEST_PASSWORD not in str(event)


# Filters


def test_filter_by_space(supervisor, tank):
    other = supervisor.post("/api/spaces", json=NEW_SPACE | {"name": "Tank 8"}).json()

    response = supervisor.get("/api/audit", params={"space_id": other["id"]})

    assert actions(response) == ["space_created"]
    assert response.json()["events"][0]["space_name"] == "Tank 8"


def test_filter_by_action(supervisor, tank):
    response = supervisor.get("/api/audit", params={"action": "permit_opened"})

    assert actions(response) == ["permit_opened"]


def test_unknown_action_is_refused(supervisor):
    assert supervisor.get("/api/audit", params={"action": "made_up"}).status_code == 422


def test_filter_by_time(supervisor, db):
    now = datetime.now(UTC)
    for days_ago in (3, 2, 1):
        add_events(db, 1, created_at=now - timedelta(days=days_ago))

    response = supervisor.get(
        "/api/audit",
        params={
            "since": (now - timedelta(days=2, hours=1)).isoformat(),
            "until": (now - timedelta(days=1)).isoformat(),  # not included
        },
    )

    [event] = response.json()["events"]
    assert event["created_at"].startswith((now - timedelta(days=2)).date().isoformat())


def test_long_logs_come_in_pages(supervisor, db):
    add_events(db, 150)

    first = supervisor.get("/api/audit").json()
    second = supervisor.get(
        "/api/audit", params={"before_id": first["next_before_id"]}
    ).json()

    assert len(first["events"]) == 100
    assert len(second["events"]) == 50
    assert second["next_before_id"] is None
    all_ids = [e["id"] for e in first["events"] + second["events"]]
    assert all_ids == sorted(all_ids, reverse=True)
    assert len(set(all_ids)) == 150  # no event twice, none missing


def test_exactly_one_full_page_has_no_next_page(supervisor, db):
    add_events(db, 100)

    assert supervisor.get("/api/audit").json()["next_before_id"] is None


# CSV download


def read_csv(response):
    body = response.content.decode("utf-8")
    assert body.startswith("﻿")  # tells Excel the file is UTF-8
    return list(csv.DictReader(io.StringIO(body[1:])))


def test_csv_download(supervisor, tank):
    response = supervisor.get("/api/audit/export.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert "sitewatch-audit-" in response.headers["content-disposition"]
    rows = read_csv(response)
    assert [row["action"] for row in rows] == ["worker_entered", "permit_opened", "space_created"]
    assert rows[0]["by"] == "Sam"
    assert rows[0]["space"] == "Tank 7"
    assert rows[0]["worker"] == "Jordan Lee"
    assert rows[0]["time_utc"].endswith("+00:00")


def test_csv_uses_the_same_filters(supervisor, tank):
    response = supervisor.get("/api/audit/export.csv", params={"action": "space_created"})

    assert [row["action"] for row in read_csv(response)] == ["space_created"]


def test_csv_has_every_event_not_just_one_page(supervisor, db):
    add_events(db, 150)

    assert len(read_csv(supervisor.get("/api/audit/export.csv"))) == 150


@pytest.mark.parametrize("name", ["=HYPERLINK(\"http://evil.example\")", "+1+1", "@SUM(A1)"])
def test_csv_cells_cannot_become_spreadsheet_formulas(supervisor, tank, name):
    supervisor.post(f"/api/spaces/{tank['id']}/entries", json={"worker_name": name})

    newest = read_csv(supervisor.get("/api/audit/export.csv"))[0]

    assert newest["worker"] == f"'{name}"


def test_csv_keeps_accents(supervisor, tank):
    supervisor.post(f"/api/spaces/{tank['id']}/entries", json={"worker_name": "Zoë Ångström"})

    assert read_csv(supervisor.get("/api/audit/export.csv"))[0]["worker"] == "Zoë Ångström"


# Nobody can rewrite history


@pytest.mark.parametrize(
    "change",
    [
        update(AuditEvent).values(actor_name="Someone else"),
        delete(AuditEvent),
        text("TRUNCATE audit_events CASCADE"),
    ],
    ids=["update", "delete", "truncate"],
)
def test_the_database_refuses_to_change_the_log(tank, db, change):
    with pytest.raises(Exception, match="append-only"):
        db.execute(change)
    db.rollback()

    assert db.scalar(select(AuditEvent).limit(1)).actor_name == "Sam"


def test_misspelt_actions_are_caught(db):
    with pytest.raises(ValueError, match="Unknown audit action"):
        audit.record(db, "permit_opend", actor=None, space=None)
