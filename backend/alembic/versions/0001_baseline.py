"""establish baseline schema

Revision ID: 0001_baseline
Revises: 
Create Date: 2026-09-25 12:50:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlmodel import SQLModel
import app.models  # Ensure all model tables are registered in SQLModel.metadata

# revision identifiers, used by Alembic.
revision: str = "0001_baseline"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Establish baseline schema.

    If database is fresh, create all tables.
    If database already has tables (e.g. existing development database),
    safely acknowledge the baseline without attempting duplicate creation.
    """
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # Only create tables that do not already exist in the database
    tables_to_create = [
        table for name, table in SQLModel.metadata.tables.items()
        if name not in existing_tables
    ]

    if tables_to_create:
        SQLModel.metadata.create_all(bind, tables=tables_to_create)


def downgrade() -> None:
    """Downgrade baseline schema."""
    bind = op.get_bind()
    SQLModel.metadata.drop_all(bind)
