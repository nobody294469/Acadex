"""Add Phase 15 hosted-beta readiness tables and student moderation fields.

Revision ID: 0016_hosted_beta_readiness
Revises: 0015_assistant_conversations
Create Date: 2026-12-04 16:12:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0016_hosted_beta_readiness"
down_revision: Union[str, Sequence[str], None] = "0015_assistant_conversations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    student_cols = {c["name"] for c in inspector.get_columns("students")}
    if "is_admin" not in student_cols:
        op.add_column("students", sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "is_suspended" not in student_cols:
        op.add_column("students", sa.Column("is_suspended", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "suspended_reason" not in student_cols:
        op.add_column("students", sa.Column("suspended_reason", sa.Text(), nullable=True))
    if "age_verified_18_plus" not in student_cols:
        op.add_column("students", sa.Column("age_verified_18_plus", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "invited_by_code" not in student_cols:
        op.add_column("students", sa.Column("invited_by_code", sa.String(length=64), nullable=True))

    if "invite_codes" not in existing_tables:
        op.create_table(
            "invite_codes",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("code", sa.String(length=64), nullable=False),
            sa.Column("created_by_student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("max_uses", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("uses_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("expires_at", sa.DateTime(), nullable=True),
            sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("note", sa.String(length=255), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_invite_codes_code", "invite_codes", ["code"], unique=True)

    if "student_ai_credentials" not in existing_tables:
        op.create_table(
            "student_ai_credentials",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("provider_id", sa.String(length=32), nullable=False),
            sa.Column("encrypted_api_key", sa.Text(), nullable=False),
            sa.Column("key_hint", sa.String(length=16), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("student_id", "provider_id", name="uq_student_provider_credential"),
        )
        op.create_index("ix_student_ai_credentials_student_id", "student_ai_credentials", ["student_id"], unique=False)
        op.create_index("ix_student_ai_credentials_provider_id", "student_ai_credentials", ["provider_id"], unique=False)

    if "hosted_runtime_config" not in existing_tables:
        op.create_table(
            "hosted_runtime_config",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("registration_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("shared_ai_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("uploads_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("emergency_disable_reason", sa.String(length=500), nullable=True),
            sa.Column("updated_by_student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )

    if "admin_audit_logs" not in existing_tables:
        op.create_table(
            "admin_audit_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("admin_student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("action", sa.String(length=80), nullable=False),
            sa.Column("target_type", sa.String(length=50), nullable=True),
            sa.Column("target_id", sa.String(length=80), nullable=True),
            sa.Column("detail", sa.String(length=500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_admin_audit_logs_admin_student_id", "admin_audit_logs", ["admin_student_id"], unique=False)
        op.create_index("ix_admin_audit_logs_action", "admin_audit_logs", ["action"], unique=False)
        op.create_index("ix_admin_audit_logs_created_at", "admin_audit_logs", ["created_at"], unique=False)

    # PostgreSQL GIN index for native full-text search on study_material_passages
    if bind.dialect.name == "postgresql" and "study_material_passages" in existing_tables:
        op.execute(
            sa.text(
                "CREATE INDEX IF NOT EXISTS ix_study_material_passages_pg_fts "
                "ON study_material_passages USING GIN ("
                "to_tsvector('english', coalesce(heading,'') || ' ' || coalesce(locator_label,'') || ' ' || content || ' ' || coalesce(speaker_notes,''))"
                ")"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP INDEX IF EXISTS ix_study_material_passages_pg_fts"))
    for tbl in ("admin_audit_logs", "hosted_runtime_config", "student_ai_credentials", "invite_codes"):
        if tbl in existing_tables:
            op.drop_table(tbl)
    student_cols = {c["name"] for c in inspector.get_columns("students")}
    for col in ("invited_by_code", "age_verified_18_plus", "suspended_reason", "is_suspended", "is_admin"):
        if col in student_cols:
            op.drop_column("students", col)
