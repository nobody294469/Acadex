from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING
from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.subject import Subject
    from app.models.question import Question
    from app.models.attempt import ExamAttempt


class Test(SQLModel, table=True):
    __tablename__ = "tests"
    __test__ = False

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)

    title: str = Field(nullable=False)
    status: str = Field(default="not_started", nullable=False, index=True)
    scope: str = Field(nullable=False)
    difficulty: str = Field(nullable=False)
    time_limit_mins: int = Field(nullable=False)
    total_questions: int = Field(nullable=False)
    total_marks: int = Field(nullable=False)

    # Validated configuration & deterministic distribution plan stored as JSON strings
    configuration_json: str = Field(nullable=False)
    distribution_plan_json: str = Field(nullable=False)

    # Phase 10C.2D customization metadata (backward-compatible defaults for historical tests)
    question_emphasis: str = Field(default="balanced", nullable=False)
    custom_instruction: Optional[str] = Field(default=None)

    # Generation lifecycle status (distinct from exam lifecycle status)
    generation_status: str = Field(default="not_started", nullable=False, index=True)
    generation_error: Optional[str] = Field(default=None)

    # Archiving flag to preserve academic records when removed from active library
    is_archived: bool = Field(default=False, nullable=False, index=True)

    grounding_mode: str = Field(default="syllabus_only", nullable=False)
    selected_material_ids_json: Optional[str] = Field(default=None)
    citations_json: Optional[str] = Field(default=None)
    grounding_warnings_json: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    student: Optional["Student"] = Relationship()
    subject: Optional["Subject"] = Relationship()
    questions: List["Question"] = Relationship(
        back_populates="test",
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "order_by": "Question.slot_index"}
    )
    attempts: List["ExamAttempt"] = Relationship(
        back_populates="test",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )
