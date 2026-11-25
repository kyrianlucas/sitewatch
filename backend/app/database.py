"""The database connection, shared by the whole app."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

# pool_pre_ping checks a connection still works before using it, so the app
# recovers by itself if the database restarts.
engine = create_engine(
    get_settings().database_url,
    pool_pre_ping=True,
    connect_args={"connect_timeout": 3},
)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    """Parent class for all our database tables."""


def get_db() -> Iterator[Session]:
    """Give a request its own database session, and close it afterwards."""
    with SessionLocal() as session:
        yield session
