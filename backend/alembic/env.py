"""Alembic applies database changes ("migrations") in order."""

from alembic import context

from app import models  # noqa: F401  (makes Alembic aware of the tables)
from app.database import Base, engine

# Alembic compares these tables with the real database to write migrations
target_metadata = Base.metadata


def run_migrations() -> None:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Offline migrations are not supported in this project")

run_migrations()
