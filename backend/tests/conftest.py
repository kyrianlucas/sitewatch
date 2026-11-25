"""Shared test setup. pytest loads this file automatically."""

import os

# Use a separate database so tests can never touch real data.
# This must happen before anything from `app` is imported.
if not os.environ["POSTGRES_DB"].endswith("_test"):
    os.environ["POSTGRES_DB"] += "_test"

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import get_settings
from app.main import app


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


@pytest.fixture
def client():
    """A fake browser that can call our API."""
    with TestClient(app) as test_client:
        yield test_client
