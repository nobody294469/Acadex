"""Add Phase 13B source grounding provenance columns to generated artifacts.

Revision ID: 0014_source_grounding
Revises: 0013_study_materials
Create Date: 2026-12-04 13:58:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0014_source_grounding"
down_revision: Union[str, Sequence[str], None] = "0013_study_materials"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLES = (
    "study_guides",
    "study_guide_sections",
    "study_guide_messages",
    "notes",
    "learning_sessions",
    "visual_revisions",
    "tests",
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for tbl in _TABLES:
        cols = {c["name"] for c in inspector.get_columns(tbl)}
        if "grounding_mode" not in cols:
            op.add_column(
                tbl,
                sa.Column("grounding_mode", sa.String(length=40), nullable=False, server_default="syllabus_only"),
            )
        if "selected_material_ids_json" not in cols:
            op.add_column(tbl, sa.Column("selected_material_ids_json", sa.Text(), nullable=True))
        if "citations_json" not in cols:
            op.add_column(tbl, sa.Column("citations_json", sa.Text(), nullable=True))
        if "grounding_warnings_json" not in cols:
            op.add_column(tbl, sa.Column("grounding_warnings_json", sa.Text(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    for tbl in _TABLES:
        cols = {c["name"] for c in inspector.get_columns(tbl)}
        for col in ("grounding_warnings_json", "citations_json", "selected_material_ids_json", "grounding_mode"):
            if col in cols:
                op.drop_column(tbl, col)
