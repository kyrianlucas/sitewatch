from decimal import Decimal

import pytest
from sqlalchemy import select

from app.limits import LIMIT_RULES
from app.models import AuditEvent, Space

NEW_SPACE = {
    "name": "Tank 7",
    "location": "North tank farm",
    "max_entrants": 2,
    "check_in_minutes": 15,
    "h2s_max": 10,
    "o2_min": 19.5,
    "o2_max": 23.5,
    "lel_max": 10,
    "co_max": 35,
}

GAS_FIELDS = ["h2s_max", "o2_min", "o2_max", "lel_max", "co_max"]


def edit(client, space_id, **changes):
    """Edit a space the way the page does: sending back the version it last saw."""
    version = client.get(f"/api/spaces/{space_id}").json().get("version", 1)
    return client.put(
        f"/api/spaces/{space_id}", json=NEW_SPACE | changes | {"version": version}
    )


@pytest.fixture
def space(supervisor):
    response = supervisor.post("/api/spaces", json=NEW_SPACE)
    assert response.status_code == 201
    return response.json()


def events(db):
    return list(db.scalars(select(AuditEvent).order_by(AuditEvent.id)))


# Creating


def test_supervisor_can_create_a_space(space):
    assert {field: space[field] for field in NEW_SPACE} == NEW_SPACE


def test_a_new_permit_starts_closed(space):
    assert space["is_open"] is False


def test_nobody_can_create_a_space_that_is_already_open(supervisor):
    response = supervisor.post("/api/spaces", json=NEW_SPACE | {"is_open": True})

    assert response.json()["is_open"] is False


def test_limits_are_stored_exactly(supervisor, db):
    supervisor.post("/api/spaces", json=NEW_SPACE | {"o2_min": 19.7, "h2s_max": 9.1})

    stored = db.scalar(select(Space))
    assert stored.o2_min == Decimal("19.7")
    assert stored.h2s_max == Decimal("9.1")


def test_names_must_be_unique_ignoring_case(supervisor, space):
    response = supervisor.post("/api/spaces", json=NEW_SPACE | {"name": " TANK 7 "})

    assert response.status_code == 409


@pytest.mark.parametrize("field", list(NEW_SPACE))
def test_every_detail_is_required(supervisor, field):
    incomplete = {key: value for key, value in NEW_SPACE.items() if key != field}

    assert supervisor.post("/api/spaces", json=incomplete).status_code == 422


# Limits


def test_default_limits():
    defaults = {field: rule.default for field, rule in LIMIT_RULES.items()}

    assert defaults == {
        "max_entrants": 2,
        "check_in_minutes": 15,
        "h2s_max": 10,
        "o2_min": 19.5,
        "o2_max": 23.5,
        "lel_max": 10,
        "co_max": 35,
    }


def test_default_limits_are_accepted_by_the_api(supervisor):
    rules = supervisor.get("/api/spaces/limits").json()
    defaults = {field: rule["default"] for field, rule in rules.items()}

    response = supervisor.post(
        "/api/spaces", json={"name": "Tank 8", "location": "South"} | defaults
    )

    assert response.status_code == 201


@pytest.mark.parametrize("field", list(LIMIT_RULES))
def test_values_at_the_edge_are_allowed_and_past_it_are_not(supervisor, field):
    rule = LIMIT_RULES[field]

    def try_value(name, value):
        body = NEW_SPACE | {"name": name, field: value}
        return supervisor.post("/api/spaces", json=body).status_code

    assert try_value("Lowest", rule.lowest) == 201
    assert try_value("Highest", rule.highest) == 201
    assert try_value("Too low", round(rule.lowest - rule.step, 1)) == 422
    assert try_value("Too high", round(rule.highest + rule.step, 1)) == 422


def test_normal_air_is_never_an_alarm():
    normal_oxygen = 20.9

    assert LIMIT_RULES["o2_min"].highest < normal_oxygen < LIMIT_RULES["o2_max"].lowest


@pytest.mark.parametrize("field", GAS_FIELDS)
@pytest.mark.parametrize("bad_value", [None, "", "NaN", "Infinity", True, "lots"])
def test_gas_limits_must_be_real_numbers(supervisor, field, bad_value):
    response = supervisor.post("/api/spaces", json=NEW_SPACE | {field: bad_value})

    assert response.status_code == 422


def test_limits_with_extra_decimals_are_rejected_not_rounded(supervisor):
    assert supervisor.post("/api/spaces", json=NEW_SPACE | {"h2s_max": 9.96}).status_code == 422


@pytest.mark.parametrize("bad_value", [1.5, "2", True, None])
def test_max_entrants_must_be_a_whole_number(supervisor, bad_value):
    response = supervisor.post("/api/spaces", json=NEW_SPACE | {"max_entrants": bad_value})

    assert response.status_code == 422


# Viewing


def test_attendant_can_view_spaces(space, attendant):
    assert attendant.get("/api/spaces").json() == [space]
    assert attendant.get(f"/api/spaces/{space['id']}").json() == space


@pytest.mark.parametrize("space_id", ["999", "2147483647"])
def test_unknown_space_is_not_found(supervisor, space_id):
    assert supervisor.get(f"/api/spaces/{space_id}").status_code == 404
    assert edit(supervisor, space_id).status_code == 404
    assert supervisor.post(f"/api/spaces/{space_id}/open").status_code == 404


@pytest.mark.parametrize("space_id", ["0", "-1", "2147483648", "tank"])
def test_impossible_ids_are_rejected(supervisor, space_id):
    assert supervisor.get(f"/api/spaces/{space_id}").status_code == 422


# Editing


def test_attendant_cannot_change_anything(space, attendant):
    url = f"/api/spaces/{space['id']}"

    assert attendant.post("/api/spaces", json=NEW_SPACE | {"name": "X"}).status_code == 403
    assert edit(attendant, space["id"], co_max=25).status_code == 403
    assert attendant.post(f"{url}/open").status_code == 403
    assert attendant.post(f"{url}/close").status_code == 403
    assert attendant.get("/api/spaces").json() == [space]


def test_supervisor_can_edit_a_space(supervisor, space):
    url = f"/api/spaces/{space['id']}"

    response = edit(supervisor, space["id"], co_max=25.5)

    assert response.status_code == 200
    assert supervisor.get(url).json()["co_max"] == 25.5


def test_editing_cannot_bypass_the_limits(supervisor, space):
    url = f"/api/spaces/{space['id']}"

    assert edit(supervisor, space["id"], h2s_max=100).status_code == 422
    assert supervisor.get(url).json()["h2s_max"] == 10


def test_a_space_cannot_be_renamed_to_a_taken_name(supervisor, space):
    other = supervisor.post("/api/spaces", json=NEW_SPACE | {"name": "Tank 8"}).json()

    response = edit(supervisor, other["id"], name="Tank 7")

    assert response.status_code == 409
    assert supervisor.get(f"/api/spaces/{other['id']}").json()["name"] == "Tank 8"


def test_permit_can_be_opened_and_closed(supervisor, space):
    url = f"/api/spaces/{space['id']}"

    assert supervisor.post(f"{url}/open").json()["is_open"] is True
    assert supervisor.post(f"{url}/close").json()["is_open"] is False


# Audit log


def test_creating_a_space_is_logged_with_its_limits(space, db):
    [event] = events(db)

    assert event.action == "space_created"
    assert event.actor_name == "Sam"
    assert event.space_name == "Tank 7"
    assert event.details["h2s_max"] == 10
    assert event.details["o2_min"] == 19.5


def test_edits_log_only_what_changed(supervisor, space, db):
    edit(supervisor, space["id"], o2_min=19.8)

    assert events(db)[-1].action == "space_updated"
    assert events(db)[-1].details == {"o2_min": {"from": 19.5, "to": 19.8}}


def test_an_edit_that_changes_nothing_is_not_logged(supervisor, space, db):
    edit(supervisor, space["id"])

    assert len(events(db)) == 1


def test_opening_twice_is_logged_once(supervisor, space, db):
    supervisor.post(f"/api/spaces/{space['id']}/open")
    supervisor.post(f"/api/spaces/{space['id']}/open")
    supervisor.post(f"/api/spaces/{space['id']}/close")

    actions = [event.action for event in events(db)]
    assert actions == ["space_created", "permit_opened", "permit_closed"]


def test_a_failed_change_is_not_logged(supervisor, space, db):
    supervisor.post("/api/spaces", json=NEW_SPACE)
    edit(supervisor, space["id"], h2s_max=100)

    assert len(events(db)) == 1
