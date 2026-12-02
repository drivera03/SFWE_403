"""Apply pending database revisions before the application serves requests."""
from pathlib import Path

from alembic import command
from alembic.config import Config


def upgrade_database():
    backend_dir = Path(__file__).resolve().parent.parent
    command.upgrade(Config(str(backend_dir / "alembic.ini")), "head")
