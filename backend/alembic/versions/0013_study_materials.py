"""Add Phase 13A study_materials, study_material_passages, and FTS5 index.

Revision ID: 0013_study_materials
Revises: 0012_unified_exam_resources
Create Date: 2026-12-04 12:55:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0013_study_materials"
down_revision: Union[str, Sequence[str], None] = "0012_unified_exam_resources"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "study_materials" not in existing_tables:
        op.create_table(
            "study_materials",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id"), nullable=True),
            sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id"), nullable=True),
            sa.Column("title", sa.String(length=300), nullable=False),
            sa.Column("original_filename", sa.String(length=300), nullable=False),
            sa.Column("resource_type", sa.String(length=50), nullable=False, server_default="lecture_slides"),
            sa.Column("mime_type", sa.String(length=120), nullable=False),
            sa.Column("file_ext", sa.String(length=16), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("content_hash", sa.String(length=64), nullable=False),
            sa.Column("storage_path", sa.Text(), nullable=False),
            sa.Column("processing_status", sa.String(length=40), nullable=False, server_default="pending"),
            sa.Column("extraction_version", sa.String(length=20), nullable=False, server_default="13a.1"),
            sa.Column("page_or_slide_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("passage_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("non_text_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("warnings_json", sa.Text(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        for col in ("student_id", "subject_id", "unit_id", "topic_id", "resource_type", "content_hash", "processing_status"):
            op.create_index(f"ix_study_materials_{col}", "study_materials", [col], unique=False)

    if "study_material_passages" not in existing_tables:
        op.create_table(
            "study_material_passages",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("material_id", sa.Integer(), sa.ForeignKey("study_materials.id"), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id"), nullable=True),
            sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id"), nullable=True),
            sa.Column("passage_index", sa.Integer(), nullable=False),
            sa.Column("locator_type", sa.String(length=20), nullable=False),
            sa.Column("locator_number", sa.Integer(), nullable=True),
            sa.Column("locator_label", sa.String(length=200), nullable=False),
            sa.Column("heading", sa.String(length=300), nullable=True),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("speaker_notes", sa.Text(), nullable=True),
            sa.Column("has_non_text_content", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("non_text_note", sa.Text(), nullable=True),
            sa.Column("char_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("estimated_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        for col in ("material_id", "student_id", "subject_id", "unit_id", "topic_id"):
            op.create_index(f"ix_study_material_passages_{col}", "study_material_passages", [col], unique=False)

    if bind.dialect.name == "sqlite" and "study_material_passages_fts" not in existing_tables:
        try:
            op.execute(
                sa.text(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS study_material_passages_fts USING fts5("
                    "passage_id UNINDEXED, material_id UNINDEXED, subject_id UNINDEXED, "
                    "heading, locator_label, content, speaker_notes, "
                    "tokenize='porter unicode61')"
                )
            )
        except Exception:
            # Non-FTS5 SQLite builds fall back to deterministic Python scoring
            pass


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    if bind.dialect.name == "sqlite" and "study_material_passages_fts" in existing_tables:
        op.execute(sa.text("DROP TABLE IF EXISTS study_material_passages_fts"))
    if "study_material_passages" in existing_tables:
        op.drop_table("study_material_passages")
    if "study_materials" in existing_tables:
        op.drop_table("study_materials")
