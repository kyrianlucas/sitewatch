from alembic import command
from alembic.config import Config


def test_migrations_match_the_models():
    """Fails if someone changes models.py but forgets to write a migration."""
    command.check(Config("alembic.ini"))


def test_migrations_can_be_undone_and_redone():
    config = Config("alembic.ini")
    command.downgrade(config, "base")
    command.upgrade(config, "head")
