"""add generation_status and generation_error to tests

Revision ID: 0002_add_test_generation_fields
Revises: 0001_baseline
Create Date: 2026-09-25 12:51:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_add_test_generation_fields"
down_revision: Union[str, Sequence[str], None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add generation_status and generation_error to tests table safely."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("tests")}

    with op.batch_alter_table("tests", schema=None) as batch_op:
        if "generation_status" not in existing_cols:
            batch_op.add_column(
                sa.Column(
                    "generation_status",
                    sa.String(),
                    nullable=False,
                    server_default="not_started",
                )
            )
            batch_op.create_index(
                "ix_tests_generation_status",
                ["generation_status"],
                unique=False,
            )
        if "generation_error" not in existing_cols:
            batch_op.add_column(
                sa.Column(
                    "generation_error",
                    sa.String(),
                    nullable=True,
                )
            )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("tests", schema=None) as batch_op:
        batch_op.drop_index("ix_tests_generation_status")
        batch_op.drop_column("generation_error")
        batch_op.drop_column("generation_status")
