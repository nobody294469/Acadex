from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING
from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.test import Test
    from app.models.subject import Unit, Topic


class Question(SQLModel, table=True):
    __tablename__ = "questions"

    id: Optional[int] = Field(default=None, primary_key=True)
    test_id: int = Field(foreign_key="tests.id", nullable=False, index=True)
    unit_id: int = Field(foreign_key="units.id", nullable=False, index=True)
    primary_topic_id: int = Field(foreign_key="topics.id", nullable=False, index=True)
    secondary_topic_ids_json: Optional[str] = Field(default=None)

    slot_index: int = Field(nullable=False, index=True)  # 1-indexed order within the test
    question_type: str = Field(nullable=False, index=True)  # mcq, short_answer, long_answer, numerical
    difficulty: str = Field(nullable=False, index=True)  # easy, medium, hard
    marks: int = Field(nullable=False)

    question_text: str = Field(nullable=False)
    options_json: Optional[str] = Field(default=None)  # JSON list of 4 options for MCQ
    correct_answer: Optional[str] = Field(default=None, nullable=True)  # Canonical correct answer for MCQ/Numerical, optional for subjective questions
    explanation: Optional[str] = Field(default=None)
    solution_steps_json: Optional[str] = Field(default=None)  # JSON list of solution steps
    rubric_json: Optional[str] = Field(default=None)  # JSON list of key points / rubric criteria
    numerical_data_json: Optional[str] = Field(default=None)  # Given data, variables, units

    validation_status: str = Field(default="approved", nullable=False)
    generation_attempt: int = Field(default=1, nullable=False)
    provenance: str = Field(default="unknown", nullable=False)  # ai_live, mock, unknown
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    test: Optional["Test"] = Relationship(back_populates="questions")
    unit: Optional["Unit"] = Relationship()
    primary_topic: Optional["Topic"] = Relationship()
