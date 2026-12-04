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
        pg_connect_args["sslmode"] = (settings.DATABASE_SSL_MODE or "require").strip()
    if settings.DATABASE_SSL_ROOT_CERT and os.path.exists(settings.DATABASE_SSL_ROOT_CERT):
        pg_connect_args["sslrootcert"] = settings.DATABASE_SSL_ROOT_CERT
    engine = create_engine(
        settings.DATABASE_URL,
        echo=False,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        connect_args=pg_connect_args,
    )


def run_migrations(custom_engine: Engine | None = None) -> None:
    """Run all pending Alembic migrations up to head using migration credentials when configured."""
    disposable_engine: Engine | None = None
    if custom_engine is not None:
        target_engine = custom_engine
    elif settings.MIGRATION_DATABASE_URL:
        mig_args: dict[str, str] = {}
        mig_lower = settings.MIGRATION_DATABASE_URL.lower()
        if "sslmode=" not in mig_lower and "localhost" not in mig_lower and "127.0.0.1" not in mig_lower:
            mig_args["sslmode"] = (settings.DATABASE_SSL_MODE or "require").strip()
        if settings.DATABASE_SSL_ROOT_CERT and os.path.exists(settings.DATABASE_SSL_ROOT_CERT):
            mig_args["sslrootcert"] = settings.DATABASE_SSL_ROOT_CERT
        disposable_engine = create_engine(settings.MIGRATION_DATABASE_URL, echo=False, connect_args=mig_args)
        target_engine = disposable_engine
    else:
        target_engine = engine

    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    alembic_ini_path = os.path.join(backend_dir, "alembic.ini")
    alembic_dir_path = os.path.join(backend_dir, "alembic")

    alembic_cfg = Config(alembic_ini_path)
    alembic_cfg.set_main_option("script_location", alembic_dir_path)
    alembic_cfg.set_main_option("sqlalchemy.url", str(target_engine.url))

    try:
        with target_engine.connect() as connection:
            alembic_cfg.attributes["connection"] = connection
            command.upgrade(alembic_cfg, "head")
            connection.commit()
    finally:
        if disposable_engine is not None:
            disposable_engine.dispose()


def init_db(target_engine: Engine | None = None) -> None:
    """Initialize database by running Alembic migrations unless skipped for least-privilege runtime."""
    if target_engine is None and settings.SKIP_STARTUP_MIGRATIONS:
        logger.info("SKIP_STARTUP_MIGRATIONS=true: skipping runtime DDL migrations.")
        return
    eng = target_engine or engine
    if ":memory:" in str(eng.url):
        SQLModel.metadata.create_all(eng)
    else:
        run_migrations(eng)


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
