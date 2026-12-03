"""Add student_activities and topic_progress tables for Phase 7.3.

Revision ID: 0006_add_activity_and_topic_progress
Revises: 0005_add_ai_usage_and_provenance
Create Date: 2026-11-28 20:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0006_add_activity_and_topic_progress"
down_revision: Union[str, Sequence[str], None] = "0005_add_ai_usage_and_provenance"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "student_activities" not in existing_tables:
        op.create_table(
            "student_activities",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=True),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id"), nullable=True),
            sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id"), nullable=True),
            sa.Column("activity_type", sa.String(), nullable=False),
            sa.Column("entity_type", sa.String(), nullable=True),
            sa.Column("entity_id", sa.Integer(), nullable=True),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("description", sa.String(), nullable=True),
            sa.Column("source_origin", sa.String(), nullable=False, server_default="recorded"),
            sa.Column("dedupe_key", sa.String(), nullable=True),
            sa.Column("metadata_json", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_student_activities_student_id", "student_activities", ["student_id"], unique=False)
        op.create_index("ix_student_activities_subject_id", "student_activities", ["subject_id"], unique=False)
        op.create_index("ix_student_activities_unit_id", "student_activities", ["unit_id"], unique=False)
        op.create_index("ix_student_activities_topic_id", "student_activities", ["topic_id"], unique=False)
        op.create_index("ix_student_activities_activity_type", "student_activities", ["activity_type"], unique=False)
        op.create_index("ix_student_activities_dedupe_key", "student_activities", ["dedupe_key"], unique=False)
        op.create_index("ix_student_activities_created_at", "student_activities", ["created_at"], unique=False)

    if "topic_progress" not in existing_tables:
        op.create_table(
            "topic_progress",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id"), nullable=False),
            sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id"), nullable=False),
            sa.Column("learning_status", sa.String(), nullable=False, server_default="not_started"),
            sa.Column("is_marked_studied", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("marked_studied_at", sa.DateTime(), nullable=True),
            sa.Column("has_learning_session", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("has_notes", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("has_revision", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("last_revised_at", sa.DateTime(), nullable=True),
            sa.Column("last_activity_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("student_id", "topic_id", name="uq_topic_progress_student_topic"),
        )
        op.create_index("ix_topic_progress_student_id", "topic_progress", ["student_id"], unique=False)
        op.create_index("ix_topic_progress_subject_id", "topic_progress", ["subject_id"], unique=False)
        op.create_index("ix_topic_progress_unit_id", "topic_progress", ["unit_id"], unique=False)
        op.create_index("ix_topic_progress_topic_id", "topic_progress", ["topic_id"], unique=False)
        op.create_index("ix_topic_progress_learning_status", "topic_progress", ["learning_status"], unique=False)
        op.create_index("ix_topic_progress_last_activity_at", "topic_progress", ["last_activity_at"], unique=False)


def downgrade() -> None:
    op.drop_table("topic_progress")
    op.drop_table("student_activities")
