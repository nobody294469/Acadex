"""Add study_guides, study_guide_sections, generation_jobs, and study_guide_messages tables.

Revision ID: 0010_study_guides_and_jobs
Revises: 0009_curriculum_meta
Create Date: 2026-11-29 13:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0010_study_guides_and_jobs"
down_revision: Union[str, Sequence[str], None] = "0009_curriculum_meta"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "study_guides" not in existing:
        op.create_table(
            "study_guides",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False, index=True),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False, index=True),
            sa.Column("material_type", sa.String(), nullable=False, server_default="learn_guide"),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("scope_type", sa.String(), nullable=False, server_default="unit"),
            sa.Column("scope_snapshot_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("study_purpose", sa.String(), nullable=False, server_default="learn_from_scratch"),
            sa.Column("format_or_mode", sa.String(), nullable=False, server_default="detailed"),
            sa.Column("detail_level", sa.String(), nullable=False, server_default="standard"),
            sa.Column("study_time_minutes", sa.Integer(), nullable=True),
            sa.Column("custom_instruction", sa.Text(), nullable=True),
            sa.Column("status", sa.String(), nullable=False, server_default="planned"),
            sa.Column("total_sections", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("completed_sections", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_edited", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("provenance", sa.String(), nullable=False, server_default="unknown"),
            sa.Column("provider", sa.String(), nullable=True),
            sa.Column("model", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if "study_guide_sections" not in existing:
        op.create_table(
            "study_guide_sections",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("guide_id", sa.Integer(), sa.ForeignKey("study_guides.id"), nullable=False, index=True),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id"), nullable=True),
            sa.Column("unit_title", sa.String(), nullable=False),
            sa.Column("section_order", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("topic_ids_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("topic_titles_json", sa.Text(), nullable=False, server_default="[]"),
            sa.Column("status", sa.String(), nullable=False, server_default="pending"),
            sa.Column("content_json", sa.Text(), nullable=True),
            sa.Column("source_note_id", sa.Integer(), nullable=True),
            sa.Column("source_learning_session_id", sa.Integer(), nullable=True),
            sa.Column("is_edited", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("provenance", sa.String(), nullable=False, server_default="unknown"),
            sa.Column("provider", sa.String(), nullable=True),
            sa.Column("model", sa.String(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if "generation_jobs" not in existing:
        op.create_table(
            "generation_jobs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False, index=True),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False, index=True),
            sa.Column("guide_id", sa.Integer(), sa.ForeignKey("study_guides.id"), nullable=False, index=True),
            sa.Column("status", sa.String(), nullable=False, server_default="planned"),
            sa.Column("plan_json", sa.Text(), nullable=False, server_default="{}"),
            sa.Column("call_budget", sa.Integer(), nullable=False, server_default="10"),
            sa.Column("calls_used", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("token_budget", sa.Integer(), nullable=False, server_default="20000"),
            sa.Column("tokens_used", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("reused_sections", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("completed_sections", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_sections", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if "study_guide_messages" not in existing:
        op.create_table(
            "study_guide_messages",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("guide_id", sa.Integer(), sa.ForeignKey("study_guides.id"), nullable=False, index=True),
            sa.Column("section_id", sa.Integer(), sa.ForeignKey("study_guide_sections.id"), nullable=True),
            sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id"), nullable=True),
            sa.Column("role", sa.String(), nullable=False),
            sa.Column("action_type", sa.String(), nullable=True),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("provenance", sa.String(), nullable=False, server_default="unknown"),
            sa.Column("provider", sa.String(), nullable=True),
            sa.Column("model", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )


def downgrade() -> None:
    pass
