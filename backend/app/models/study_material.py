from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class StudyMaterial(SQLModel, table=True):
    __tablename__ = "study_materials"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="units.id", nullable=True, index=True)
    topic_id: Optional[int] = Field(default=None, foreign_key="topics.id", nullable=True, index=True)

    title: str = Field(nullable=False)
    original_filename: str = Field(nullable=False)
    resource_type: str = Field(default="lecture_slides", nullable=False, index=True)
    mime_type: str = Field(nullable=False)
    file_ext: str = Field(nullable=False)
    file_size_bytes: int = Field(default=0, nullable=False)
    content_hash: str = Field(nullable=False, index=True)
    storage_path: str = Field(nullable=False)

    processing_status: str = Field(default="pending", nullable=False, index=True)
    extraction_version: str = Field(default="13a.1", nullable=False)
    page_or_slide_count: int = Field(default=0, nullable=False)
    passage_count: int = Field(default=0, nullable=False)
    non_text_count: int = Field(default=0, nullable=False)
    warnings_json: Optional[str] = Field(default=None)
    error_message: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StudyMaterialPassage(SQLModel, table=True):
    __tablename__ = "study_material_passages"

    id: Optional[int] = Field(default=None, primary_key=True)
    material_id: int = Field(foreign_key="study_materials.id", nullable=False, index=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="units.id", nullable=True, index=True)
    topic_id: Optional[int] = Field(default=None, foreign_key="topics.id", nullable=True, index=True)

    passage_index: int = Field(nullable=False)
    locator_type: str = Field(nullable=False)  # page | slide | section
    locator_number: Optional[int] = Field(default=None)
    locator_label: str = Field(nullable=False)
    heading: Optional[str] = Field(default=None)
    content: str = Field(nullable=False)
    speaker_notes: Optional[str] = Field(default=None)
    has_non_text_content: bool = Field(default=False, nullable=False)
    non_text_note: Optional[str] = Field(default=None)
    char_count: int = Field(default=0, nullable=False)
    estimated_tokens: int = Field(default=0, nullable=False)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
