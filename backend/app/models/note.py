from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING
from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.subject import Subject, Unit, Topic


class Note(SQLModel, table=True):
    __tablename__ = "notes"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    unit_id: int = Field(foreign_key="units.id", nullable=False, index=True)
    topic_id: Optional[int] = Field(default=None, foreign_key="topics.id", nullable=True, index=True)

    note_type: str = Field(nullable=False, index=True)
    title: str = Field(nullable=False)
    custom_instruction: Optional[str] = Field(default=None)

    # Structured note content stored as JSON string
    content_json: str = Field(nullable=False)
    
    # State tracking
    is_edited: bool = Field(default=False, nullable=False)
    provenance: str = Field(default="unknown", nullable=False)  # ai_live, mock, unknown
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)
    grounding_mode: str = Field(default="syllabus_only", nullable=False)
    selected_material_ids_json: Optional[str] = Field(default=None)
    citations_json: Optional[str] = Field(default=None)
    grounding_warnings_json: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    student: Optional["Student"] = Relationship()
    subject: Optional["Subject"] = Relationship()
    unit: Optional["Unit"] = Relationship()
    topic: Optional["Topic"] = Relationship()
