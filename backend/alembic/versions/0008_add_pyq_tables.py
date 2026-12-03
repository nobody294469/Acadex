"""Add PYQ tables for Phase 9.

Revision ID: 0008_add_pyq_tables
Revises: 0007_add_visual_revisions
Create Date: 2026-11-28 22:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0008_add_pyq_tables"
down_revision: Union[str, Sequence[str], None] = "0007_add_visual_revisions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "pyq_papers" not in existing_tables:
        op.create_table(
            "pyq_papers",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("original_filename", sa.String(), nullable=True),
            sa.Column("file_path", sa.String(), nullable=True),
            sa.Column("file_hash", sa.String(), nullable=True),
            sa.Column("source_type", sa.String(), nullable=False, server_default="pasted_text"),
            sa.Column("page_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("exam_year", sa.Integer(), nullable=True),
            sa.Column("semester", sa.String(), nullable=True),
            sa.Column("exam_session", sa.String(), nullable=True),
            sa.Column("institution", sa.String(), nullable=True),
            sa.Column("course_branch", sa.String(), nullable=True),
            sa.Column("subject_code", sa.String(), nullable=True),
            sa.Column("syllabus_version", sa.String(), nullable=True),
            sa.Column("exam_type", sa.String(), nullable=True),
            sa.Column("duration_mins", sa.Integer(), nullable=True),
            sa.Column("max_attainable_marks", sa.Float(), nullable=True),
            sa.Column("total_offered_marks", sa.Float(), nullable=True),
            sa.Column("compulsory_marks", sa.Float(), nullable=True),
            sa.Column("optional_marks", sa.Float(), nullable=True),
            sa.Column("extraction_status", sa.String(), nullable=False, server_default="pending"),
            sa.Column("review_status", sa.String(), nullable=False, server_default="unreviewed"),
            sa.Column("error_message", sa.String(), nullable=True),
            sa.Column("raw_text_excerpt", sa.String(), nullable=True),
            sa.Column("provenance", sa.String(), nullable=False, server_default="deterministic"),
            sa.Column("provider", sa.String(), nullable=True),
            sa.Column("model", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_pyq_papers_student_id", "pyq_papers", ["student_id"])
        op.create_index("ix_pyq_papers_subject_id", "pyq_papers", ["subject_id"])
        op.create_index("ix_pyq_papers_file_hash", "pyq_papers", ["file_hash"])
        op.create_index("ix_pyq_papers_exam_year", "pyq_papers", ["exam_year"])
        op.create_index("ix_pyq_papers_extraction_status", "pyq_papers", ["extraction_status"])
        op.create_index("ix_pyq_papers_review_status", "pyq_papers", ["review_status"])

    if "pyq_choice_groups" not in existing_tables:
        op.create_table(
            "pyq_choice_groups",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("paper_id", sa.Integer(), sa.ForeignKey("pyq_papers.id"), nullable=False),
            sa.Column("group_label", sa.String(), nullable=False),
            sa.Column("instruction_text", sa.String(), nullable=True),
            sa.Column("rule_type", sa.String(), nullable=False, server_default="all_compulsory"),
            sa.Column("required_count", sa.Integer(), nullable=True),
            sa.Column("offered_count", sa.Integer(), nullable=True),
            sa.Column("marks_per_question", sa.Float(), nullable=True),
            sa.Column("attainable_marks", sa.Float(), nullable=True),
            sa.Column("is_ambiguous", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        )
        op.create_index("ix_pyq_choice_groups_paper_id", "pyq_choice_groups", ["paper_id"])

    if "pyq_questions" not in existing_tables:
        op.create_table(
            "pyq_questions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("paper_id", sa.Integer(), sa.ForeignKey("pyq_papers.id"), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
            sa.Column("choice_group_id", sa.Integer(), sa.ForeignKey("pyq_choice_groups.id"), nullable=True),
            sa.Column("question_number", sa.String(), nullable=False),
            sa.Column("parent_question_number", sa.String(), nullable=True),
            sa.Column("original_text", sa.String(), nullable=False),
            sa.Column("normalized_text", sa.String(), nullable=False),
            sa.Column("text_fingerprint", sa.String(), nullable=False),
            sa.Column("marks", sa.Float(), nullable=True),
            sa.Column("source_page", sa.Integer(), nullable=True),
            sa.Column("source_excerpt", sa.String(), nullable=True),
            sa.Column("question_type", sa.String(), nullable=False, server_default="short_answer"),
            sa.Column("is_compulsory", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("has_diagram_dependency", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("is_out_of_syllabus", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("extraction_confidence", sa.String(), nullable=False, server_default="medium"),
            sa.Column("mapping_status", sa.String(), nullable=False, server_default="unmapped"),
            sa.Column("student_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("suggested_answer_json", sa.String(), nullable=True),
            sa.Column("answer_provenance", sa.String(), nullable=True),
            sa.Column("answer_provider", sa.String(), nullable=True),
            sa.Column("answer_model", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_pyq_questions_paper_id", "pyq_questions", ["paper_id"])
        op.create_index("ix_pyq_questions_student_id", "pyq_questions", ["student_id"])
        op.create_index("ix_pyq_questions_subject_id", "pyq_questions", ["subject_id"])
        op.create_index("ix_pyq_questions_text_fingerprint", "pyq_questions", ["text_fingerprint"])
        op.create_index("ix_pyq_questions_mapping_status", "pyq_questions", ["mapping_status"])

    if "pyq_topic_mappings" not in existing_tables:
        op.create_table(
            "pyq_topic_mappings",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("pyq_question_id", sa.Integer(), sa.ForeignKey("pyq_questions.id"), nullable=False),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id"), nullable=True),
            sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id"), nullable=True),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("mapping_status", sa.String(), nullable=False, server_default="unmapped"),
            sa.Column("evidence_reason", sa.String(), nullable=True),
            sa.Column("source", sa.String(), nullable=False, server_default="deterministic"),
        )
        op.create_index("ix_pyq_topic_mappings_pyq_question_id", "pyq_topic_mappings", ["pyq_question_id"])
        op.create_index("ix_pyq_topic_mappings_unit_id", "pyq_topic_mappings", ["unit_id"])
        op.create_index("ix_pyq_topic_mappings_topic_id", "pyq_topic_mappings", ["topic_id"])

    if "pyq_review_records" not in existing_tables:
        op.create_table(
            "pyq_review_records",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("paper_id", sa.Integer(), sa.ForeignKey("pyq_papers.id"), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("action", sa.String(), nullable=False),
            sa.Column("details_json", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_pyq_review_records_paper_id", "pyq_review_records", ["paper_id"])


def downgrade() -> None:
    op.drop_table("pyq_review_records")
    op.drop_table("pyq_topic_mappings")
    op.drop_table("pyq_questions")
    op.drop_table("pyq_choice_groups")
    op.drop_table("pyq_papers")
