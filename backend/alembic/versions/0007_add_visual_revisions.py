"""Add visual_revisions table for Phase 8.

Revision ID: 0007_add_visual_revisions
Revises: 0006_add_activity_and_topic_progress
Create Date: 2026-11-28 21:05:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0007_add_visual_revisions"
down_revision: Union[str, Sequence[str], None] = "0006_add_activity_and_topic_progress"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "visual_revisions" not in existing_tables:
        op.create_table(
            "visual_revisions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id"), nullable=True),
            sa.Column("scope_type", sa.String(), nullable=False, server_default="topic"),
            sa.Column("selected_topic_ids_json", sa.String(), nullable=False, server_default="[]"),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("visual_format", sa.String(), nullable=False),
            sa.Column("detail_level", sa.String(), nullable=False, server_default="standard"),
            sa.Column("theme", sa.String(), nullable=False, server_default="academic_infographic"),
            sa.Column("page_size", sa.String(), nullable=False, server_default="a4_portrait"),
            sa.Column("schema_version", sa.String(), nullable=False, server_default="1.0"),
            sa.Column("content_json", sa.String(), nullable=False),
            sa.Column("original_content_json", sa.String(), nullable=True),
            sa.Column("validation_status", sa.String(), nullable=False, server_default="valid"),
            sa.Column("validation_report_json", sa.String(), nullable=False, server_default="{}"),
            sa.Column("is_edited", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("provenance", sa.String(), nullable=False, server_default="mock"),
            sa.Column("provider", sa.String(), nullable=True),
            sa.Column("model", sa.String(), nullable=True),
            sa.Column("last_export_png_path", sa.String(), nullable=True),
            sa.Column("last_export_pdf_path", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_visual_revisions_student_id", "visual_revisions", ["student_id"], unique=False)
        op.create_index("ix_visual_revisions_subject_id", "visual_revisions", ["subject_id"], unique=False)
        op.create_index("ix_visual_revisions_unit_id", "visual_revisions", ["unit_id"], unique=False)
        op.create_index("ix_visual_revisions_visual_format", "visual_revisions", ["visual_format"], unique=False)
        op.create_index("ix_visual_revisions_created_at", "visual_revisions", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_table("visual_revisions")
