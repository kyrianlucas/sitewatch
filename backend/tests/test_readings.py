from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.main import app
from app.models import AuditEvent, GasReading
from tests.test_spaces import NEW_SPACE

NORMAL_AIR = {"h2s": 0.2, "o2": 20.9, "lel": 0.3, "co": 0.4}


@pytest.fixture
def space(supervisor):
    """A space with its permit still closed. Its monitor runs anyway."""
    return supervisor.post("/api/spaces", json=NEW_SPACE).json()


def send(monitor, space_id, **levels):
    return monitor.post(
        "/api/sensors/readings", json={"space_id": space_id} | NORMAL_AIR | levels
    )


def count_readings(db):
    return db.scalar(select(func.count()).select_from(GasReading))


# The sensor key


def sensor_routes():
    return [
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
        if path.startswith("/api/sensors/")
    ]


def test_there_are_sensor_routes_to_check():
    assert ("POST", "/api/sensors/readings") in sensor_routes()


@pytest.mark.parametrize(("method", "path"), sensor_routes())
@pytest.mark.parametrize("key", [None, "", "wrong-key-wrong-key-wrong-key"])
def test_sensor_routes_need_the_right_key(client, method, path, key):
    headers = {} if key is None else {"X-Sensor-Key": key}

    assert client.request(method, path, headers=headers).status_code == 401


def test_a_user_login_is_not_a_sensor_key(attendant, space):
    assert send(attendant, space["id"]).status_code == 401


def test_a_short_key_on_the_server_counts_as_not_set_up(sensor, space, monkeypatch):
    monkeypatch.setattr(get_settings(), "sensor_api_key", "change-me")
    sensor.headers["X-Sensor-Key"] = "change-me"

    assert send(sensor, space["id"]).status_code == 401


# Sending readings


def test_monitor_can_list_the_spaces(sensor, space):
    assert sensor.get("/api/sensors/spaces").json() == [{"id": space["id"], "name": "Tank 7"}]


def test_reading_is_saved_with_the_server_time(sensor, space, db):
    before = datetime.now(UTC)

    response = send(sensor, space["id"], h2s=4.5)

    assert response.status_code == 201
    assert response.json()["h2s"] == 4.5
    assert response.json()["o2"] == 20.9
    reading = db.scalar(select(GasReading))
    assert reading.h2s == Decimal("4.5")
    assert before <= reading.recorded_at <= datetime.now(UTC)


def test_monitor_cannot_choose_the_time(sensor, space, db):
    send(sensor, space["id"], recorded_at="2000-01-01T00:00:00Z")

    assert db.scalar(select(GasReading)).recorded_at.year != 2000


def test_readings_arrive_while_the_permit_is_closed(sensor, space):
    assert space["is_open"] is False
    assert send(sensor, space["id"]).status_code == 201


@pytest.mark.parametrize(
    ("gas", "bad_value"),
    [
        ("h2s", -0.1),
        ("h2s", 500.1),
        ("o2", 30.1),
        ("lel", 100.1),
        ("co", 2000.1),
        ("co", 1.25),  # more decimal places than a monitor shows
        ("o2", "NaN"),
        ("lel", "Infinity"),
        ("h2s", None),
        ("co", "lots"),
    ],
)
def test_impossible_readings_are_refused(sensor, space, db, gas, bad_value):
    assert send(sensor, space["id"], **{gas: bad_value}).status_code == 422
    assert count_readings(db) == 0


@pytest.mark.parametrize(("gas", "top"), [("h2s", 500), ("o2", 30), ("lel", 100), ("co", 2000)])
def test_top_of_each_range_is_accepted(sensor, space, gas, top):
    assert send(sensor, space["id"], **{gas: top}).status_code == 201


def test_every_gas_is_required(sensor, space):
    reading = {"space_id": space["id"], "h2s": 0, "o2": 20.9, "lel": 0}

    assert sensor.post("/api/sensors/readings", json=reading).status_code == 422


def test_unknown_space_is_not_found(sensor):
    assert send(sensor, 999).status_code == 404


def test_readings_do_not_fill_the_audit_log(sensor, space, db):
    events_before = db.scalar(select(func.count()).select_from(AuditEvent))

    send(sensor, space["id"])

    assert db.scalar(select(func.count()).select_from(AuditEvent)) == events_before
