"""The Alembic migrations must build exactly the schema the ORM models describe."""

from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine

from app.db import Base
from app import models  # noqa: F401

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _config(db_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.attributes["db_url"] = db_url
    return cfg


def test_upgrade_head_matches_models(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'migrated.db'}"
    command.upgrade(_config(db_url), "head")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"Models and migrations differ; run `alembic revision --autogenerate`: {diff}"


def test_downgrade_to_base(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'migrated.db'}"
    cfg = _config(db_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
