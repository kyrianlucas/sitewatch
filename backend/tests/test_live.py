"""The live feed over WebSockets.

receive_json() waits until a message arrives, so each test only calls it when
a message is sure to come.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update
from starlette.websockets import WebSocketDisconnect

from app import live
from app.auth import SESSION_COOKIE
from app.live import CLOSE_LOGGED_OUT, CLOSE_SERVER_ERROR, CLOSE_TOO_SLOW, VIEWER_QUEUE_SIZE
from app.models import LoginSession
from app.routers import live as live_route
from tests.test_readings import send
from tests.test_spaces import NEW_SPACE, edit


def connect(browser, **headers):
    """Open the live feed as this browser.

    The test browser only sends secure cookies to https addresses, not wss ones,
    so pass the login cookie by hand.
    """
    token = browser.cookies.get(SESSION_COOKIE)
    if token:
        headers["cookie"] = f"{SESSION_COOKIE}={token}"
    return browser.websocket_connect("wss://testserver/api/live", headers=headers)


def closed_with(feed):
    with pytest.raises(WebSocketDisconnect) as closed:
        feed.receive_json()
    return closed.value.code


# Who may connect


def test_feed_needs_a_login(client):
    with connect(client) as feed:
        assert closed_with(feed) == CLOSE_LOGGED_OUT


def test_other_websites_are_refused(attendant):
    with pytest.raises(WebSocketDisconnect) as refused:
        with connect(attendant, origin="https://evil.example"):
            pass

    assert refused.value.code == 1008


def test_the_app_itself_may_connect(attendant):
    with connect(attendant, origin="http://localhost:5173") as feed:
        assert feed.receive_json()["type"] == "snapshot"


# What it sends


def test_first_message_has_every_space_and_its_latest_reading(supervisor, attendant, sensor):
    space = supervisor.post("/api/spaces", json=NEW_SPACE).json()
    send(sensor, space["id"], h2s=1.0)
    send(sensor, space["id"], h2s=2.0)

    with connect(attendant) as feed:
        snapshot = feed.receive_json()

    assert snapshot["type"] == "snapshot"
    assert [space["name"] for space in snapshot["spaces"]] == ["Tank 7"]
    assert [(r["space_id"], r["h2s"]) for r in snapshot["readings"]] == [(space["id"], 2.0)]
    server_time = datetime.fromisoformat(snapshot["server_time"])
    assert abs(server_time - datetime.now(UTC)) < timedelta(seconds=5)


def test_new_spaces_are_pushed(supervisor, attendant):
    with connect(attendant) as feed:
        feed.receive_json()

        supervisor.post("/api/spaces", json=NEW_SPACE)

        message = feed.receive_json()
        assert message["type"] == "space"
        assert message["space"]["name"] == "Tank 7"


def test_permits_and_people_inside_are_pushed(supervisor, attendant):
    space = supervisor.post("/api/spaces", json=NEW_SPACE).json()

    with connect(attendant) as feed:
        feed.receive_json()

        supervisor.post(f"/api/spaces/{space['id']}/open")
        assert feed.receive_json()["space"]["is_open"] is True

        attendant.post(f"/api/spaces/{space['id']}/entries", json={"worker_name": "Jordan Lee"})
        [entry] = feed.receive_json()["space"]["active_entries"]
        assert entry["worker_name"] == "Jordan Lee"

        attendant.post(f"/api/entries/{entry['id']}/exit")
        assert feed.receive_json()["space"]["active_entries"] == []


def test_readings_are_pushed(supervisor, attendant, sensor):
    space = supervisor.post("/api/spaces", json=NEW_SPACE).json()

    with connect(attendant) as feed:
        feed.receive_json()

        send(sensor, space["id"], h2s=3.3)

        message = feed.receive_json()
        assert message["type"] == "reading"
        assert message["reading"]["space_id"] == space["id"]
        assert message["reading"]["h2s"] == 3.3


def test_refused_and_empty_changes_are_not_pushed(supervisor, attendant):
    space = supervisor.post("/api/spaces", json=NEW_SPACE).json()
    url = f"/api/spaces/{space['id']}"

    with connect(attendant) as feed:
        feed.receive_json()

        assert attendant.post(f"{url}/open").status_code == 403
        supervisor.post(f"{url}/close")  # already closed
        edit(supervisor, space["id"])  # nothing different
        assert attendant.post(f"{url}/entries", json={"worker_name": "Jo"}).status_code == 409
        supervisor.post(f"{url}/open")  # a real change

        # So the first message must be about the real change
        assert feed.receive_json()["space"]["is_open"] is True


def test_every_open_page_gets_each_update(supervisor, attendant):
    with connect(attendant) as first, connect(supervisor) as second:
        first.receive_json()
        second.receive_json()

        supervisor.post("/api/spaces", json=NEW_SPACE)

        assert first.receive_json()["space"]["name"] == "Tank 7"
        assert second.receive_json()["space"]["name"] == "Tank 7"


# When it closes


def test_logging_out_closes_the_feed(attendant):
    with connect(attendant) as feed:
        feed.receive_json()

        attendant.post("/api/auth/logout")

        assert closed_with(feed) == CLOSE_LOGGED_OUT


def test_someone_else_logging_out_does_not_close_my_feed(supervisor, attendant, sensor):
    space = supervisor.post("/api/spaces", json=NEW_SPACE).json()

    with connect(attendant) as feed:
        feed.receive_json()

        supervisor.post("/api/auth/logout")
        send(sensor, space["id"])

        assert feed.receive_json()["type"] == "reading"


def test_an_expired_login_closes_the_feed(attendant, db, monkeypatch):
    monkeypatch.setattr(live_route, "SESSION_CHECK_SECONDS", 0.05)

    with connect(attendant) as feed:
        feed.receive_json()

        db.execute(update(LoginSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        db.commit()

        assert closed_with(feed) == CLOSE_LOGGED_OUT


def test_a_failed_update_makes_pages_reconnect(supervisor, attendant, monkeypatch):
    """If the database cannot be read, close the feeds rather than leave them out of date."""

    def database_down(space_id):
        raise ConnectionError("database down")

    with connect(attendant) as feed:
        feed.receive_json()
        monkeypatch.setattr(live, "_load_space_message", database_down)

        supervisor.post("/api/spaces", json=NEW_SPACE)

        assert closed_with(feed) == CLOSE_SERVER_ERROR


def test_a_page_that_stops_reading_is_dropped():
    async def flood():
        viewer = live.Viewer(token_hash="abc")
        for number in range(VIEWER_QUEUE_SIZE + 1):
            viewer.send({"number": number})
        await asyncio.sleep(0)  # let the queued sends run
        return viewer

    viewer = asyncio.run(flood())

    assert viewer.closed.is_set()
    assert viewer.close_code == CLOSE_TOO_SLOW
