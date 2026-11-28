"""Shared test setup. pytest loads this file automatically."""

import os

# Use a separate database so tests can never touch real data.
# This must happen before anything from `app` is imported.
if not os.environ["POSTGRES_DB"].endswith("_test"):
    os.environ["POSTGRES_DB"] += "_test"
# Test with the safe setting, whatever .env says
os.environ["COOKIE_SECURE"] = "true"
# Known values, so tests do not depend on .env
os.environ["SENSOR_API_KEY"] = "test-sensor-key-0123456789"
os.environ["FRONTEND_ORIGINS"] = "http://localhost:5173"

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Role, User
from app.security import hash_password
from app.throttle import login_throttle

TEST_PASSWORD = "correct-horse-battery"
SENSOR_KEY = os.environ["SENSOR_API_KEY"]


@pytest.fixture(scope="session", autouse=True)
def test_database():
    """Create the test database if needed, then build its tables."""
    url = get_settings().database_url
    # A database cannot be created from inside itself, so connect to the
    # built-in "postgres" database to do it.
    admin_engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as connection:
        exists = connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
        )
        if not exists:
            quoted_name = connection.dialect.identifier_preparer.quote(url.database)
            connection.execute(text(f"CREATE DATABASE {quoted_name}"))
    admin_engine.dispose()

    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def clean_tables(test_database):
    """Start every test with empty tables, so tests cannot affect each other."""
    assert engine.url.database.endswith("_test")
    with engine.begin() as connection:
        # The audit log refuses deletes (migration 0006). "replica" mode switches
        # triggers off for this one connection, which only a database admin may do.
        connection.execute(text("SET LOCAL session_replication_role = replica"))
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())


@pytest.fixture(autouse=True)
def forget_failed_logins():
    """Wrong passwords in one test must not lock accounts in the next."""
    login_throttle.clear()


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def make_client():
    """Make fake browsers, each with its own cookies."""
    clients = []

    def make() -> TestClient:
        # https, because login cookies are only sent over HTTPS
        test_client = TestClient(app, base_url="https://testserver")
        clients.append(test_client)
        return test_client

    yield make
    for test_client in clients:
        test_client.close()


@pytest.fixture
def client(make_client):
    """A browser that is not logged in."""
    return make_client()


@pytest.fixture
def make_user(db):
    def make(username: str, role: Role) -> User:
        user = User(
            username=username,
            full_name=username.title(),
            password_hash=hash_password(TEST_PASSWORD),
            role=role,
        )
        db.add(user)
        db.commit()
        return user

    return make


@pytest.fixture
def log_in(make_client, make_user):
    """Create a user and return a browser logged in as them."""

    def log_in_as(username: str, role: Role) -> TestClient:
        make_user(username, role)
        browser = make_client()
        response = browser.post(
            "/api/auth/login", json={"username": username, "password": TEST_PASSWORD}
        )
        assert response.status_code == 200
        return browser

    return log_in_as


@pytest.fixture
def supervisor(log_in):
    return log_in("sam", Role.SUPERVISOR)


@pytest.fixture
def attendant(log_in):
    return log_in("alex", Role.ATTENDANT)


@pytest.fixture
def sensor(make_client):
    """A gas monitor: no login, but it sends the sensor key."""
    monitor = make_client()
    monitor.headers["X-Sensor-Key"] = SENSOR_KEY
    return monitor
