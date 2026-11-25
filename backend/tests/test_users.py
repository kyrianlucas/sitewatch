import pytest
from sqlalchemy import update

from app.models import Role, User

NEW_USER = {
    "username": "jordan",
    "full_name": "Jordan Lee",
    "password": "a-long-password",
    "role": "attendant",
}


def test_supervisor_can_create_a_user_who_can_then_log_in(supervisor, client):
    response = supervisor.post("/api/users", json=NEW_USER)

    assert response.status_code == 201
    assert "password" not in response.text
    login = client.post(
        "/api/auth/login", json={"username": "jordan", "password": NEW_USER["password"]}
    )
    assert login.status_code == 200
    assert login.json()["role"] == "attendant"


def test_supervisor_can_list_users(supervisor):
    supervisor.post("/api/users", json=NEW_USER)

    usernames = [user["username"] for user in supervisor.get("/api/users").json()]

    assert usernames == ["jordan", "sam"]


def test_attendant_cannot_manage_users(attendant):
    assert attendant.get("/api/users").status_code == 403
    assert attendant.post("/api/users", json=NEW_USER).status_code == 403


def test_role_change_applies_straight_away(supervisor, db):
    db.execute(update(User).values(role=Role.ATTENDANT))
    db.commit()

    assert supervisor.get("/api/users").status_code == 403


def test_usernames_must_be_unique_ignoring_case(supervisor):
    supervisor.post("/api/users", json=NEW_USER)

    response = supervisor.post("/api/users", json=NEW_USER | {"username": "JORDAN"})

    assert response.status_code == 409


@pytest.mark.parametrize(
    "bad_value",
    [
        {"username": "ab"},
        {"username": "has space"},
        {"full_name": "   "},
        {"full_name": "two\nlines"},
        {"password": "too-short"},
        {"password": "x" * 129},
        {"role": "admin"},
    ],
)
def test_bad_details_are_rejected(supervisor, bad_value):
    assert supervisor.post("/api/users", json=NEW_USER | bad_value).status_code == 422
