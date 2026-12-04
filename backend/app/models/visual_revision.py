from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class VisualRevision(SQLModel, table=True):
    __tablename__ = "visual_revisions"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="units.id", nullable=True, index=True)

    scope_type: str = Field(default="topic", nullable=False)
    selected_topic_ids_json: str = Field(default="[]", nullable=False)

    title: str = Field(nullable=False)
    visual_format: str = Field(nullable=False, index=True)
    detail_level: str = Field(default="standard", nullable=False)
    theme: str = Field(default="academic_infographic", nullable=False)
    page_size: str = Field(default="a4_portrait", nullable=False)
    schema_version: str = Field(default="1.0", nullable=False)

    content_json: str = Field(nullable=False)
    original_content_json: Optional[str] = Field(default=None)

    validation_status: str = Field(default="valid", nullable=False)
    validation_report_json: str = Field(default="{}", nullable=False)

    is_edited: bool = Field(default=False, nullable=False)
    provenance: str = Field(default="mock", nullable=False)
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)
    grounding_mode: str = Field(default="syllabus_only", nullable=False)
    selected_material_ids_json: Optional[str] = Field(default=None)
    citations_json: Optional[str] = Field(default=None)
    grounding_warnings_json: Optional[str] = Field(default=None)

    last_export_png_path: Optional[str] = Field(default=None)
    last_export_pdf_path: Optional[str] = Field(default=None)

    study_purpose: Optional[str] = Field(default=None)
    custom_instruction: Optional[str] = Field(default=None)
    recommendation_reason: Optional[str] = Field(default=None)
    pack_id: Optional[str] = Field(default=None, index=True)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
