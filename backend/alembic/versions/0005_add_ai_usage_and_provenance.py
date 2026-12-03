"""Add AI usage accounting tables and resource provenance columns.

Revision ID: 0005_add_ai_usage_and_provenance
Revises: 0004_add_test_archived
Create Date: 2026-11-28 15:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0005_add_ai_usage_and_provenance"
down_revision: Union[str, Sequence[str], None] = "0004_add_test_archived"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Create ai_operations table
    if "ai_operations" not in existing_tables:
        op.create_table(
            "ai_operations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("operation_id", sa.String(), nullable=False),
            sa.Column("idempotency_key", sa.String(), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=True),
            sa.Column("task_category", sa.String(), nullable=False),
            sa.Column("execution_mode", sa.String(), nullable=False),
            sa.Column("status", sa.String(), nullable=False, server_default="in_progress"),
            sa.Column("token_budget", sa.Integer(), nullable=False, server_default="4096"),
            sa.Column("actual_calls_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_input_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_output_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("unknown_tokens_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_latency_ms", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("final_outcome", sa.String(), nullable=True),
            sa.Column("error_message", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("completed_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_ai_operations_operation_id", "ai_operations", ["operation_id"], unique=True)
        op.create_index("ix_ai_operations_idempotency_key", "ai_operations", ["idempotency_key"], unique=False)
        op.create_index("ix_ai_operations_student_id", "ai_operations", ["student_id"], unique=False)
        op.create_index("ix_ai_operations_subject_id", "ai_operations", ["subject_id"], unique=False)
        op.create_index("ix_ai_operations_task_category", "ai_operations", ["task_category"], unique=False)
        op.create_index("ix_ai_operations_execution_mode", "ai_operations", ["execution_mode"], unique=False)
        op.create_index("ix_ai_operations_status", "ai_operations", ["status"], unique=False)
        op.create_index("ix_ai_operations_created_at", "ai_operations", ["created_at"], unique=False)

    # 2. Create ai_provider_calls table
    if "ai_provider_calls" not in existing_tables:
        op.create_table(
            "ai_provider_calls",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("operation_id", sa.String(), nullable=False),
            sa.Column("provider_id", sa.String(), nullable=False),
            sa.Column("requested_model", sa.String(), nullable=False),
            sa.Column("actual_model", sa.String(), nullable=True),
            sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("status", sa.String(), nullable=False, server_default="success"),
            sa.Column("error_category", sa.String(), nullable=True),
            sa.Column("retry_reason", sa.String(), nullable=True),
            sa.Column("input_tokens", sa.Integer(), nullable=True),
            sa.Column("output_tokens", sa.Integer(), nullable=True),
            sa.Column("total_tokens", sa.Integer(), nullable=True),
            sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column("provider_request_id", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_ai_provider_calls_operation_id", "ai_provider_calls", ["operation_id"], unique=False)
        op.create_index("ix_ai_provider_calls_provider_id", "ai_provider_calls", ["provider_id"], unique=False)
        op.create_index("ix_ai_provider_calls_status", "ai_provider_calls", ["status"], unique=False)
        op.create_index("ix_ai_provider_calls_created_at", "ai_provider_calls", ["created_at"], unique=False)

    # 3. Create ai_quota_reservations table
    if "ai_quota_reservations" not in existing_tables:
        op.create_table(
            "ai_quota_reservations",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("reservation_id", sa.String(), nullable=False),
            sa.Column("student_id", sa.Integer(), nullable=True),
            sa.Column("provider_id", sa.String(), nullable=False),
            sa.Column("model_id", sa.String(), nullable=False),
            sa.Column("task_category", sa.String(), nullable=False),
            sa.Column("reserved_tokens", sa.Integer(), nullable=False, server_default="4096"),
            sa.Column("status", sa.String(), nullable=False, server_default="active"),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column("reconciled_at", sa.DateTime(), nullable=True),
        )
        op.create_index("ix_ai_quota_reservations_reservation_id", "ai_quota_reservations", ["reservation_id"], unique=True)
        op.create_index("ix_ai_quota_reservations_student_id", "ai_quota_reservations", ["student_id"], unique=False)
        op.create_index("ix_ai_quota_reservations_provider_id", "ai_quota_reservations", ["provider_id"], unique=False)
        op.create_index("ix_ai_quota_reservations_model_id", "ai_quota_reservations", ["model_id"], unique=False)
        op.create_index("ix_ai_quota_reservations_status", "ai_quota_reservations", ["status"], unique=False)
        op.create_index("ix_ai_quota_reservations_expires_at", "ai_quota_reservations", ["expires_at"], unique=False)

    # 4. Add provenance columns to existing resources safely
    def add_provenance_columns(table_name: str):
        if table_name in existing_tables:
            cols = {c["name"] for c in inspector.get_columns(table_name)}
            if "provenance" not in cols:
                op.add_column(table_name, sa.Column("provenance", sa.String(), nullable=False, server_default="unknown"))
            if "provider" not in cols:
                op.add_column(table_name, sa.Column("provider", sa.String(), nullable=True))
            if "model" not in cols:
                op.add_column(table_name, sa.Column("model", sa.String(), nullable=True))

    for target in ["notes", "questions", "evaluation_results", "learning_sessions", "revision_sessions"]:
        add_provenance_columns(target)


def downgrade() -> None:
    pass
