"""The database connection, shared by the whole app."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import MetaData, create_engine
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

    # Give every rule in the database a predictable name, so that later
    # migrations can refer to it.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def get_db() -> Iterator[Session]:
    """Give a request its own database session, and close it afterwards."""
    with SessionLocal() as session:
        yield session


# Shorthand: a route that asks for `db: Db` is given a database session
Db = Annotated[Session, Depends(get_db)]
