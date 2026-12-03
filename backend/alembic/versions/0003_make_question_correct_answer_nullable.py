"""make question correct_answer nullable

Revision ID: 0003_make_question_correct_answer_nullable
Revises: 0002_add_test_generation_fields
Create Date: 2026-09-25 14:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003_make_question_correct_answer_nullable"
down_revision: Union[str, Sequence[str], None] = "0002_add_test_generation_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Make correct_answer nullable on questions table using SQLite batch alteration."""
    with op.batch_alter_table("questions", schema=None) as batch_op:
        batch_op.alter_column(
            "correct_answer",
            existing_type=sa.String(),
            nullable=True,
        )


def downgrade() -> None:
    """Revert correct_answer to NOT NULL on questions table."""
    with op.batch_alter_table("questions", schema=None) as batch_op:
        batch_op.alter_column(
            "correct_answer",
            existing_type=sa.String(),
            nullable=False,
        )
