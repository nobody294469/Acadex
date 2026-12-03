"""Add Phase 10C.2D customization columns to visual_revisions and tests.

Revision ID: 0011_visual_and_test_customization
Revises: 0010_study_guides_and_jobs
Create Date: 2026-11-29 13:24:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0011_visual_and_test_customization"
down_revision: Union[str, Sequence[str], None] = "0010_study_guides_and_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    vr_cols = {c["name"] for c in inspector.get_columns("visual_revisions")}
    with op.batch_alter_table("visual_revisions") as batch_op:
        if "study_purpose" not in vr_cols:
            batch_op.add_column(sa.Column("study_purpose", sa.String(length=50), nullable=True))
        if "custom_instruction" not in vr_cols:
            batch_op.add_column(sa.Column("custom_instruction", sa.Text(), nullable=True))
        if "recommendation_reason" not in vr_cols:
            batch_op.add_column(sa.Column("recommendation_reason", sa.Text(), nullable=True))
        if "pack_id" not in vr_cols:
            batch_op.add_column(sa.Column("pack_id", sa.String(length=64), nullable=True))
            batch_op.create_index("ix_visual_revisions_pack_id", ["pack_id"], unique=False)

    test_cols = {c["name"] for c in inspector.get_columns("tests")}
    with op.batch_alter_table("tests") as batch_op:
        if "question_emphasis" not in test_cols:
            batch_op.add_column(
                sa.Column("question_emphasis", sa.String(length=40), nullable=False, server_default="balanced")
            )
        if "custom_instruction" not in test_cols:
            batch_op.add_column(sa.Column("custom_instruction", sa.Text(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    test_cols = {c["name"] for c in inspector.get_columns("tests")}
    with op.batch_alter_table("tests") as batch_op:
        if "custom_instruction" in test_cols:
            batch_op.drop_column("custom_instruction")
        if "question_emphasis" in test_cols:
            batch_op.drop_column("question_emphasis")

    vr_cols = {c["name"] for c in inspector.get_columns("visual_revisions")}
    with op.batch_alter_table("visual_revisions") as batch_op:
        if "pack_id" in vr_cols:
            batch_op.drop_index("ix_visual_revisions_pack_id")
            batch_op.drop_column("pack_id")
        if "recommendation_reason" in vr_cols:
            batch_op.drop_column("recommendation_reason")
        if "custom_instruction" in vr_cols:
            batch_op.drop_column("custom_instruction")
        if "study_purpose" in vr_cols:
            batch_op.drop_column("study_purpose")
