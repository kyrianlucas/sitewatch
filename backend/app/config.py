"""Settings, read from environment variables (which come from the .env file)."""

from functools import lru_cache

from pydantic_settings import BaseSettings
from sqlalchemy import URL


class Settings(BaseSettings):
    # The three without a default are required: the app refuses to start without them.
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "db"
    postgres_port: int = 5432

    # "Secure" cookies are only sent over HTTPS. Turn off only on your own computer.
    cookie_secure: bool = True
    # Long enough for a 12-hour shift
    session_hours: int = 12

    # Used once, to create the first two accounts in an empty database
    seed_supervisor_password: str = ""
    seed_attendant_password: str = ""

    # The gas monitors (or the simulator) must send this key with every reading.
    # Shorter than 20 characters counts as "not set up", and all readings are refused.
    sensor_api_key: str = ""

    # Web pages allowed to open the live feed, separated by commas. This stops
    # another website from opening it with a logged-in user's cookie.
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def allowed_origins(self) -> set[str]:
        return {origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()}

    @property
    def database_url(self) -> URL:
        # URL.create escapes special characters in the password for us
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    """Read the settings once, then reuse them."""
    return Settings()
