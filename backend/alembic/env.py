import os
import sys
from logging.config import fileConfig
from sqlalchemy import engine_from_config, pool, event
from sqlmodel import SQLModel
from alembic import context

# Ensure backend root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Import configuration and all models to ensure complete metadata registration
from app.core.config import settings
import app.models

# Alembic Config object
config = context.config

# Set sqlalchemy.url from application settings if not explicitly passed or if using default relative URL
existing_url = config.get_main_option("sqlalchemy.url")
if not existing_url or existing_url == "sqlite:///./study.db":
    config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = SQLModel.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,  # Critical for SQLite column/constraint changes
    )

    with context.begin_transaction():
        context.run_migrations()


def _ensure_pg_version_table_width(connection) -> None:
    """Widen alembic_version.version_num on PostgreSQL so revision IDs >32 chars succeed."""
    if connection.dialect.name != "postgresql":
        return
    connection.exec_driver_sql(
        "CREATE TABLE IF NOT EXISTS alembic_version ("
        "version_num VARCHAR(128) NOT NULL, "
        "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)"
        ")"
    )
    connection.exec_driver_sql(
        "ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)"
    )
    connection.commit()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    connection = config.attributes.get("connection", None)
    if connection is not None:
        if str(connection.engine.url).startswith("sqlite"):
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        _ensure_pg_version_table_width(connection)
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
        return

    url = settings.MIGRATION_DATABASE_URL or config.get_main_option("sqlalchemy.url") or settings.DATABASE_URL
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = url

    connect_args = {"check_same_thread": False} if str(url).startswith("sqlite") else {}
    if not str(url).startswith("sqlite"):
        url_lower = str(url).lower()
        if "sslmode=" not in url_lower and "localhost" not in url_lower and "127.0.0.1" not in url_lower:
            connect_args["sslmode"] = (settings.DATABASE_SSL_MODE or "require").strip()
        if settings.DATABASE_SSL_ROOT_CERT and os.path.exists(settings.DATABASE_SSL_ROOT_CERT):
            connect_args["sslrootcert"] = settings.DATABASE_SSL_ROOT_CERT

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args=connect_args,
    )

    with connectable.connect() as connection:
        if str(url).startswith("sqlite"):
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        _ensure_pg_version_table_width(connection)

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,  # Critical for SQLite table alterations
        )

        with context.begin_transaction():
            context.run_migrations()
        connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
