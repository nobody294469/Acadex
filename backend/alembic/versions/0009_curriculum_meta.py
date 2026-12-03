"""Add course_code, supplementary_json on subjects and description on topics.

Revision ID: 0009_curriculum_meta
Revises: 0008_add_pyq_tables
Create Date: 2026-11-29 12:25:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0009_curriculum_meta"
down_revision: Union[str, Sequence[str], None] = "0008_add_pyq_tables"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    subject_cols = {c["name"] for c in inspector.get_columns("subjects")}
    if "course_code" not in subject_cols:
        op.add_column("subjects", sa.Column("course_code", sa.String(), nullable=True))
    if "supplementary_json" not in subject_cols:
        op.add_column("subjects", sa.Column("supplementary_json", sa.Text(), nullable=True))

    topic_cols = {c["name"] for c in inspector.get_columns("topics")}
    if "description" not in topic_cols:
        op.add_column("topics", sa.Column("description", sa.Text(), nullable=True))


def downgrade() -> None:
    pass
