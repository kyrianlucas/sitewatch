from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.auth import SESSION_COOKIE
from app.main import app
from app.models import LoginSession, Role, User
from tests.conftest import TEST_PASSWORD

# The only routes that work without logging in. Anything new must be protected.
PUBLIC_ROUTES = {"/api/health", "/api/auth/login", "/api/auth/logout"}
# Gas monitors use a key instead of a login. test_readings.py checks these.
SENSOR_ROUTES = "/api/sensors/"


def login(client, username="sam", password=TEST_PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_login_returns_the_user_without_the_password(client, make_user):
    make_user("sam", Role.SUPERVISOR)

    response = login(client)

    assert response.status_code == 200
    assert response.json()["username"] == "sam"
    assert response.json()["role"] == "supervisor"
    assert "password" not in response.text


def test_login_cookie_is_protected(client, make_user):
    make_user("sam", Role.SUPERVISOR)

    cookie = login(client).headers["set-cookie"].lower()

    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=strict" in cookie


def test_username_ignores_case_and_spaces(client, make_user):
    make_user("sam", Role.SUPERVISOR)

    assert login(client, username="  SAM ").status_code == 200


def test_wrong_password_and_unknown_user_look_the_same(client, make_user):
    make_user("sam", Role.SUPERVISOR)

    wrong_password = login(client, password="not-the-password")
    unknown_user = login(client, username="nobody")

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()
    assert "set-cookie" not in wrong_password.headers


def test_me_returns_the_logged_in_user(attendant):
    assert attendant.get("/api/auth/me").json()["username"] == "alex"


def test_made_up_token_is_rejected(client):
    client.cookies.set(SESSION_COOKIE, "made-up-token")

    assert client.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected(attendant, db):
    db.execute(update(LoginSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()

    assert attendant.get("/api/auth/me").status_code == 401


def test_logout_makes_the_old_token_useless(attendant, client):
    token = attendant.cookies[SESSION_COOKIE]

    assert attendant.post("/api/auth/logout").status_code == 204

    client.cookies.set(SESSION_COOKIE, token)
    assert client.get("/api/auth/me").status_code == 401


def test_logout_works_when_not_logged_in(client):
    assert client.post("/api/auth/logout").status_code == 204


def test_passwords_and_tokens_are_not_stored_as_plain_text(attendant, db):
    user = db.scalar(select(User))
    session = db.scalar(select(LoginSession))

    assert TEST_PASSWORD not in user.password_hash
    assert session.token_hash != attendant.cookies[SESSION_COOKIE]


def all_protected_routes():
    """List every route from the API's own description of itself."""
    return [
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
        if path not in PUBLIC_ROUTES and not path.startswith(SENSOR_ROUTES)
    ]


def test_there_are_protected_routes_to_check():
    assert ("GET", "/api/users") in all_protected_routes()


@pytest.mark.parametrize(("method", "path"), all_protected_routes())
def test_every_other_route_needs_a_login(client, method, path):
    assert client.request(method, path).status_code == 401
