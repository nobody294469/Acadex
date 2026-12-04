import os
import logging
from typing import Generator
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine
from alembic.config import Config
from alembic import command
from app.core.config import settings

logger = logging.getLogger("study.database")

def build_pg_url_and_connect_args(raw_url: str) -> tuple[str, dict[str, str]]:
    """Builds a PostgreSQL URL and connect_args ensuring strict SSL settings cannot be overridden by query params."""
    parsed = urlparse(raw_url)
    q_pairs = parse_qsl(parsed.query, keep_blank_values=True)
    explicit_mode = (settings.DATABASE_SSL_MODE or "").strip()
    explicit_cert = (settings.DATABASE_SSL_ROOT_CERT or "").strip()

    if explicit_mode or explicit_cert:
        q_pairs = [(k, v) for k, v in q_pairs if k.lower() not in ("sslmode", "sslrootcert")]
    clean_url = urlunparse(parsed._replace(query=urlencode(q_pairs)))

    connect_args: dict[str, str] = {}
    url_lower = clean_url.lower()
    is_local = "localhost" in url_lower or "127.0.0.1" in url_lower
    if explicit_mode:
        connect_args["sslmode"] = explicit_mode
    elif "sslmode=" not in url_lower and not is_local:
        connect_args["sslmode"] = "require"

    if explicit_cert:
        if not os.path.exists(explicit_cert):
            if connect_args.get("sslmode") in ("verify-ca", "verify-full"):
                raise FileNotFoundError(f"Configured DATABASE_SSL_ROOT_CERT not found: {explicit_cert}")
        else:
            connect_args["sslrootcert"] = explicit_cert

    return clean_url, connect_args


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
    pg_url, pg_connect_args = build_pg_url_and_connect_args(settings.DATABASE_URL)
    engine = create_engine(
        pg_url,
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
        mig_url, mig_args = build_pg_url_and_connect_args(settings.MIGRATION_DATABASE_URL)
        disposable_engine = create_engine(mig_url, echo=False, connect_args=mig_args)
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
