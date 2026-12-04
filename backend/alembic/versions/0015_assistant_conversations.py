"""Add Phase 13C assistant_conversations and assistant_messages tables.

Revision ID: 0015_assistant_conversations
Revises: 0014_source_grounding
Create Date: 2026-12-04 14:22:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0015_assistant_conversations"
down_revision: Union[str, Sequence[str], None] = "0014_source_grounding"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    if "assistant_conversations" not in existing:
        op.create_table(
            "assistant_conversations",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
            sa.Column("unit_id", sa.Integer(), sa.ForeignKey("units.id"), nullable=True),
            sa.Column("topic_id", sa.Integer(), sa.ForeignKey("topics.id"), nullable=True),
            sa.Column("title", sa.String(length=300), nullable=False, server_default="New Study Conversation"),
            sa.Column("grounding_mode", sa.String(length=40), nullable=False, server_default="syllabus_plus_selected_sources"),
            sa.Column("selected_material_ids_json", sa.Text(), nullable=True),
            sa.Column("context_summary", sa.Text(), nullable=True),
            sa.Column("message_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        for col in ("student_id", "subject_id", "unit_id", "topic_id", "updated_at"):
            op.create_index(f"ix_assistant_conversations_{col}", "assistant_conversations", [col], unique=False)

    if "assistant_messages" not in existing:
        op.create_table(
            "assistant_messages",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("assistant_conversations.id"), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("grounding_mode", sa.String(length=40), nullable=False, server_default="syllabus_plus_selected_sources"),
            sa.Column("citations_json", sa.Text(), nullable=True),
            sa.Column("grounding_warnings_json", sa.Text(), nullable=True),
            sa.Column("follow_up_suggestions_json", sa.Text(), nullable=True),
            sa.Column("visual_analysis_used", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("visual_locator_label", sa.String(length=200), nullable=True),
            sa.Column("provenance", sa.String(length=40), nullable=False, server_default="unknown"),
            sa.Column("provider", sa.String(length=60), nullable=True),
            sa.Column("model", sa.String(length=120), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="completed"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        for col in ("conversation_id", "student_id", "subject_id", "created_at"):
            op.create_index(f"ix_assistant_messages_{col}", "assistant_messages", [col], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())
    if "assistant_messages" in existing:
        op.drop_table("assistant_messages")
    if "assistant_conversations" in existing:
        op.drop_table("assistant_conversations")
