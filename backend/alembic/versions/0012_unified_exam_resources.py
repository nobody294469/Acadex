"""Add Phase 10C.2E unified examination resource fields to pyq_papers and pyq_questions.

Revision ID: 0012_unified_exam_resources
Revises: 0011_visual_and_test_customization
Create Date: 2026-11-29 13:54:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0012_unified_exam_resources"
down_revision: Union[str, Sequence[str], None] = "0011_visual_and_test_customization"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    paper_cols = {c["name"] for c in inspector.get_columns("pyq_papers")}
    if "resource_type" not in paper_cols:
        op.add_column(
            "pyq_papers",
            sa.Column("resource_type", sa.String(length=40), nullable=False, server_default="previous_year_paper"),
        )
        op.create_index("ix_pyq_papers_resource_type", "pyq_papers", ["resource_type"], unique=False)
    if "source_description" not in paper_cols:
        op.add_column("pyq_papers", sa.Column("source_description", sa.Text(), nullable=True))
    if "teacher_or_source" not in paper_cols:
        op.add_column("pyq_papers", sa.Column("teacher_or_source", sa.String(length=200), nullable=True))
    if "extraction_completeness" not in paper_cols:
        op.add_column("pyq_papers", sa.Column("extraction_completeness", sa.String(length=40), nullable=True))
    if "extraction_gaps_json" not in paper_cols:
        op.add_column("pyq_papers", sa.Column("extraction_gaps_json", sa.Text(), nullable=True))

    q_cols = {c["name"] for c in inspector.get_columns("pyq_questions")}
    if "missing_context_reason" not in q_cols:
        op.add_column("pyq_questions", sa.Column("missing_context_reason", sa.Text(), nullable=True))
    if "answer_is_edited" not in q_cols:
        op.add_column(
            "pyq_questions",
            sa.Column("answer_is_edited", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        )
    if "answer_source_type" not in q_cols:
        op.add_column("pyq_questions", sa.Column("answer_source_type", sa.String(length=40), nullable=True))
    if "practice_attempts_count" not in q_cols:
        op.add_column(
            "pyq_questions",
            sa.Column("practice_attempts_count", sa.Integer(), nullable=False, server_default="0"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    q_cols = {c["name"] for c in inspector.get_columns("pyq_questions")}
    for col in ("practice_attempts_count", "answer_source_type", "answer_is_edited", "missing_context_reason"):
        if col in q_cols:
            op.drop_column("pyq_questions", col)

    paper_cols = {c["name"] for c in inspector.get_columns("pyq_papers")}
    if "resource_type" in paper_cols:
        op.drop_index("ix_pyq_papers_resource_type", table_name="pyq_papers")
        op.drop_column("pyq_papers", "resource_type")
    for col in ("extraction_gaps_json", "extraction_completeness", "teacher_or_source", "source_description"):
        if col in paper_cols:
            op.drop_column("pyq_papers", col)
