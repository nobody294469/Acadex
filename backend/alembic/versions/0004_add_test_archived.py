"""add is_archived to tests

Revision ID: 0004_add_test_archived
Revises: 0003_make_question_correct_answer_nullable
Create Date: 2026-09-25 15:20:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0004_add_test_archived"
down_revision: Union[str, Sequence[str], None] = "0003_make_question_correct_answer_nullable"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add is_archived column to tests table safely."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_cols = {c["name"] for c in inspector.get_columns("tests")}

    if "is_archived" not in existing_cols:
        if bind.dialect.name == "sqlite":
            op.execute("PRAGMA foreign_keys=OFF")
            op.execute("ALTER TABLE tests ADD COLUMN is_archived BOOLEAN NOT NULL DEFAULT 0")
            op.execute("CREATE INDEX IF NOT EXISTS ix_tests_is_archived ON tests (is_archived)")
            op.execute("PRAGMA foreign_keys=ON")
        else:
            op.add_column(
                "tests",
                sa.Column(
                    "is_archived",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.text("0"),
                ),
            )
            op.create_index(
                "ix_tests_is_archived",
                "tests",
                ["is_archived"],
                unique=False,
            )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("tests", schema=None) as batch_op:
        batch_op.drop_index("ix_tests_is_archived")
        batch_op.drop_column("is_archived")
