"""Phase 8: login limits, password changes, turning accounts off, and safe edits."""

import pytest
from sqlalchemy import func, select
from starlette.websockets import WebSocketDisconnect

from app import throttle
from app.live import CLOSE_LOGGED_OUT
from app.models import AuditEvent, LoginSession, Role, User
from tests.conftest import TEST_PASSWORD
from tests.test_live import connect
from tests.test_spaces import NEW_SPACE, edit

NEW_PASSWORD = "a-brand-new-password"


def log_in(client, username="alex", password=TEST_PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def logged(db, action):
    return db.scalars(select(AuditEvent).where(AuditEvent.action == action)).all()


def user_id(db, username):
    return db.scalar(select(User.id).where(User.username == username))


# Too many wrong passwords


def test_five_wrong_passwords_make_that_username_wait(client, make_user):
    make_user("alex", Role.ATTENDANT)
    for _ in range(throttle.MAX_FAILURES):
        assert log_in(client, password="wrong-password").status_code == 401

    response = log_in(client)  # even the right password must wait

    assert response.status_code == 429
    assert response.json()["detail"] == "Too many wrong passwords. Try again in 5 minutes."
    assert 0 < int(response.headers["retry-after"]) <= throttle.WINDOW_SECONDS


def test_other_usernames_are_not_affected(client, make_user):
    make_user("alex", Role.ATTENDANT)
    make_user("sam", Role.SUPERVISOR)
    for _ in range(throttle.MAX_FAILURES):
        log_in(client, password="wrong-password")

    assert log_in(client, username="sam").status_code == 200


def test_unknown_usernames_are_limited_too(client):
    """Otherwise the different answer would show which usernames exist."""
    for _ in range(throttle.MAX_FAILURES):
        log_in(client, username="nobody", password="wrong-password")

    assert log_in(client, username="nobody").status_code == 429


def test_a_good_login_resets_the_count(client, make_user):
    make_user("alex", Role.ATTENDANT)
    for _ in range(throttle.MAX_FAILURES - 1):
        log_in(client, password="wrong-password")
    log_in(client)
    for _ in range(throttle.MAX_FAILURES - 1):
        log_in(client, password="wrong-password")

    assert log_in(client).status_code == 200


def test_the_wait_ends_after_the_window(client, make_user, monkeypatch):
    make_user("alex", Role.ATTENDANT)
    for _ in range(throttle.MAX_FAILURES):
        log_in(client, password="wrong-password")

    # Pretend 5 minutes have passed
    real_clock = throttle.time.monotonic
    monkeypatch.setattr(
        throttle.time, "monotonic", lambda: real_clock() + throttle.WINDOW_SECONDS + 1
    )

    assert log_in(client).status_code == 200


# Changing your own password


def change_password(client, current=TEST_PASSWORD, new=NEW_PASSWORD):
    return client.post(
        "/api/auth/password", json={"current_password": current, "new_password": new}
    )


def test_change_my_password(attendant, make_client, db):
    assert change_password(attendant).status_code == 204

    assert log_in(make_client()).status_code == 401  # old password no longer works
    assert log_in(make_client(), password=NEW_PASSWORD).status_code == 200
    assert attendant.get("/api/auth/me").status_code == 200  # still logged in here
    assert logged(db, "password_changed")[0].actor_name == "Alex"


def test_changing_my_password_logs_out_my_other_browsers(attendant, make_client):
    other_browser = make_client()
    log_in(other_browser)

    change_password(attendant)

    assert other_browser.get("/api/auth/me").status_code == 401


def test_the_current_password_must_be_right(attendant):
    response = change_password(attendant, current="not-my-password")

    assert response.status_code == 400
    assert response.json()["detail"] == "Your current password is wrong"


def test_a_short_new_password_is_refused(attendant):
    assert change_password(attendant, new="short").status_code == 422


# A supervisor resetting someone's password


def test_supervisor_resets_a_forgotten_password(supervisor, attendant, make_client, db):
    response = supervisor.post(
        f"/api/users/{user_id(db, 'alex')}/password", json={"new_password": NEW_PASSWORD}
    )

    assert response.status_code == 204
    assert attendant.get("/api/auth/me").status_code == 401  # logged out everywhere
    assert log_in(make_client(), password=NEW_PASSWORD).status_code == 200
    [event] = logged(db, "password_reset")
    assert event.details == {"username": "alex"}
    assert NEW_PASSWORD not in str(event.details)


def test_attendants_cannot_reset_passwords(supervisor, attendant, db):
    response = attendant.post(
        f"/api/users/{user_id(db, 'sam')}/password", json={"new_password": NEW_PASSWORD}
    )

    assert response.status_code == 403


@pytest.mark.parametrize("action", ["password", "deactivate", "reactivate"])
def test_supervisors_cannot_do_this_to_themselves(supervisor, db, action):
    body = {"new_password": NEW_PASSWORD} if action == "password" else None

    response = supervisor.post(f"/api/users/{user_id(db, 'sam')}/{action}", json=body)

    assert response.status_code == 409


@pytest.mark.parametrize("action", ["deactivate", "reactivate"])
def test_unknown_user(supervisor, action):
    assert supervisor.post(f"/api/users/999/{action}").status_code == 404


# Turning accounts off


def test_turned_off_account_is_logged_out_and_cannot_log_in(supervisor, attendant, make_client, db):
    response = supervisor.post(f"/api/users/{user_id(db, 'alex')}/deactivate")

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert attendant.get("/api/auth/me").status_code == 401
    refused = log_in(make_client())
    assert refused.status_code == 403
    assert refused.json()["detail"] == "This account has been turned off. Ask a supervisor."
    assert db.scalar(select(func.count()).select_from(LoginSession).join(User).where(
        User.username == "alex")) == 0


def test_a_wrong_password_on_a_turned_off_account_gives_the_usual_answer(
    supervisor, attendant, make_client, db
):
    supervisor.post(f"/api/users/{user_id(db, 'alex')}/deactivate")

    assert log_in(make_client(), password="wrong-password").status_code == 401


def test_turning_off_closes_their_live_feed(supervisor, attendant, db):
    with connect(attendant) as feed:
        feed.receive_json()

        supervisor.post(f"/api/users/{user_id(db, 'alex')}/deactivate")

        with pytest.raises(WebSocketDisconnect) as closed:
            feed.receive_json()
    assert closed.value.code == CLOSE_LOGGED_OUT


def test_turning_back_on(supervisor, attendant, make_client, db):
    alex = user_id(db, "alex")
    supervisor.post(f"/api/users/{alex}/deactivate")

    response = supervisor.post(f"/api/users/{alex}/reactivate")

    assert response.json()["is_active"] is True
    assert log_in(make_client()).status_code == 200
    actions = [e.action for e in db.scalars(select(AuditEvent).order_by(AuditEvent.id))]
    assert actions[-2:] == ["user_deactivated", "user_reactivated"]


def test_turning_off_twice_is_logged_once(supervisor, attendant, db):
    alex = user_id(db, "alex")
    supervisor.post(f"/api/users/{alex}/deactivate")
    supervisor.post(f"/api/users/{alex}/deactivate")

    assert len(logged(db, "user_deactivated")) == 1


def test_users_list_shows_who_is_turned_off(supervisor, attendant, db):
    supervisor.post(f"/api/users/{user_id(db, 'alex')}/deactivate")

    users = {user["username"]: user["is_active"] for user in supervisor.get("/api/users").json()}

    assert users == {"alex": False, "sam": True}


# Two supervisors editing the same space


@pytest.fixture
def space(supervisor):
    return supervisor.post("/api/spaces", json=NEW_SPACE).json()


def test_new_space_starts_at_version_1(space):
    assert space["version"] == 1


def test_each_change_raises_the_version(supervisor, space):
    assert edit(supervisor, space["id"], co_max=30).json()["version"] == 2
    assert supervisor.post(f"/api/spaces/{space['id']}/open").json()["version"] == 3


def test_an_edit_from_an_old_version_is_refused(supervisor, space):
    url = f"/api/spaces/{space['id']}"
    edit(supervisor, space["id"], co_max=30)  # someone else saves first

    # This form was opened before that save, so it still has version 1
    response = supervisor.put(url, json=NEW_SPACE | {"co_max": 20, "version": 1})

    assert response.status_code == 409
    assert "changed by someone else" in response.json()["detail"]
    assert supervisor.get(url).json()["co_max"] == 30  # their change survived


@pytest.mark.parametrize("version", [None, "2", 0])
def test_an_edit_must_say_its_version(supervisor, space, version):
    body = NEW_SPACE if version is None else NEW_SPACE | {"version": version}

    assert supervisor.put(f"/api/spaces/{space['id']}", json=body).status_code == 422
