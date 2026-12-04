import os
import logging
from typing import Generator
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine
from alembic.config import Config
from alembic import command
from app.core.config import settings

logger = logging.getLogger("study.database")

# Enforce SQLite foreign keys
if settings.DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False},
        echo=False
    )

    @event.listens_for(Engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()
else:
    pg_connect_args: dict[str, str] = {}
    db_url_lower = settings.DATABASE_URL.lower()
    if (
        "sslmode=" not in db_url_lower
        and "localhost" not in db_url_lower
        and "127.0.0.1" not in db_url_lower
    ):
        pg_connect_args["sslmode"] = "require"
    engine = create_engine(
        settings.DATABASE_URL,
        echo=False,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args=pg_connect_args,
    )


def run_migrations(custom_engine: Engine | None = None) -> None:
    """Run all pending Alembic migrations up to head."""
    target_engine = custom_engine or engine
    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    alembic_ini_path = os.path.join(backend_dir, "alembic.ini")
    alembic_dir_path = os.path.join(backend_dir, "alembic")

    alembic_cfg = Config(alembic_ini_path)
    alembic_cfg.set_main_option("script_location", alembic_dir_path)
    alembic_cfg.set_main_option("sqlalchemy.url", str(target_engine.url))

    with target_engine.connect() as connection:
        alembic_cfg.attributes["connection"] = connection
        command.upgrade(alembic_cfg, "head")
        connection.commit()


def init_db(target_engine: Engine | None = None) -> None:
    """Initialize database by running Alembic migrations.

    This ensures that fresh databases get all tables created via the baseline migration,
    and existing databases receive all incremental schema updates without duplicate
    table creation or conflicts.
    """
    eng = target_engine or engine
    if ":memory:" in str(eng.url):
        SQLModel.metadata.create_all(eng)
    else:
        run_migrations(eng)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
