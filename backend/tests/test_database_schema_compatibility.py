import os
import tempfile
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlmodel import SQLModel

from app.core.database import run_migrations, init_db
from app.core.config import settings
import app.models  # Ensure all model tables are registered


def test_migrated_database_contains_all_model_tables_and_columns():
    """
    Regression Test for Schema Drift:
    Ensures that when a database is initialized/migrated via Alembic,
    EVERY table and column declared in SQLModel.metadata is present in the database.

    If a developer adds a field to an SQLModel model but does not add an Alembic migration,
    this test will fail, preventing runtime sqlite3.OperationalError: no such column.
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        tmp_engine = create_engine(
            f"sqlite:///{tmp_path}",
            connect_args={"check_same_thread": False}
        )

        # Run migrations on the fresh temporary database
        init_db(target_engine=tmp_engine)

        inspector = inspect(tmp_engine)
        db_tables = set(inspector.get_table_names())

        missing_tables = []
        missing_columns = {}

        for table_name, table in SQLModel.metadata.tables.items():
            if table_name not in db_tables:
                missing_tables.append(table_name)
                continue

            db_cols = {col["name"] for col in inspector.get_columns(table_name)}
            model_cols = {col.name for col in table.columns}

            missing = model_cols - db_cols
            if missing:
                missing_columns[table_name] = list(missing)

        assert not missing_tables, f"Tables missing in migrated database: {missing_tables}"
        assert not missing_columns, (
            f"Columns missing in migrated database (schema drift detected): {missing_columns}. "
            "Please create an Alembic migration for any new model columns!"
        )

        # Verify tests table explicitly contains generation_status and generation_error
        tests_cols = {col["name"] for col in inspector.get_columns("tests")}
        assert "generation_status" in tests_cols, "tests table missing generation_status"
        assert "generation_error" in tests_cols, "tests table missing generation_error"

    finally:
        tmp_engine.dispose()
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def test_init_db_idempotency():
    """
    Verifies that calling init_db multiple times on an already-migrated database
    is completely idempotent and succeeds without error.
    """
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        tmp_engine = create_engine(
            f"sqlite:///{tmp_path}",
            connect_args={"check_same_thread": False}
        )

        # First run: initial migration
        init_db(target_engine=tmp_engine)

        # Second run: must be no-op and succeed without errors
        init_db(target_engine=tmp_engine)

        # Third run: verify once more
        init_db(target_engine=tmp_engine)

        inspector = inspect(tmp_engine)
        assert "alembic_version" in inspector.get_table_names()
        with tmp_engine.connect() as conn:
            version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert version is not None

    finally:
        tmp_engine.dispose()
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def test_existing_study_db_has_zero_schema_drift():
    """
    Validates that the persistent study.db database matches all models in SQLModel.metadata.
    """
    backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    study_db_path = os.path.join(backend_dir, "study.db")

    if not os.path.exists(study_db_path):
        pytest.skip("study.db does not exist in backend directory")

    db_engine = create_engine(f"sqlite:///{study_db_path}")
    inspector = inspect(db_engine)
    db_tables = set(inspector.get_table_names())

    missing_tables = []
    missing_columns = {}

    for table_name, table in SQLModel.metadata.tables.items():
        if table_name not in db_tables:
            missing_tables.append(table_name)
            continue

        db_cols = {col["name"] for col in inspector.get_columns(table_name)}
        model_cols = {col.name for col in table.columns}

        diff = model_cols - db_cols
        if diff:
            missing_columns[table_name] = list(diff)

    assert not missing_tables, f"Tables missing in persistent study.db: {missing_tables}"
    assert not missing_columns, f"Columns missing in persistent study.db: {missing_columns}"

    db_engine.dispose()
