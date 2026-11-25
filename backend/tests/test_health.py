from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.database import engine, get_db
from app.main import app


def test_health_is_ok_when_database_is_up(client):
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_returns_503_when_database_is_down(client):
    class BrokenSession:
        def execute(self, *args):
            raise OperationalError("SELECT 1", {}, Exception("secret connection details"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        response = client.get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert "secret" not in response.text


def test_tests_use_a_separate_database():
    assert engine.url.database.endswith("_test")


def test_special_characters_in_password_are_safe():
    settings = Settings(postgres_user="u", postgres_password="p@ss/w:rd", postgres_db="d")

    assert settings.database_url.password == "p@ss/w:rd"
    assert settings.database_url.host == settings.postgres_host
