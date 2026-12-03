from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING
from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.test import Test
    from app.models.question import Question
    from app.models.evaluation import EvaluationResult


class ExamAttempt(SQLModel, table=True):
    __tablename__ = "exam_attempts"

    id: Optional[int] = Field(default=None, primary_key=True)
    test_id: int = Field(foreign_key="tests.id", nullable=False, index=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)

    status: str = Field(default="in_progress", nullable=False, index=True)
    # Supported statuses: not_started, in_progress, paused, submitted, auto_submitted

    evaluation_status: str = Field(default="not_evaluated", nullable=False, index=True)
    # Supported evaluation statuses: not_evaluated, evaluating, completed, failed

    started_at: datetime = Field(nullable=False)
    paused_at: Optional[datetime] = Field(default=None)
    submitted_at: Optional[datetime] = Field(default=None)

    accumulated_paused_seconds: int = Field(default=0, nullable=False)
    time_limit_seconds: int = Field(nullable=False)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    test: Optional["Test"] = Relationship(back_populates="attempts")
    student: Optional["Student"] = Relationship()
    answers: List["AttemptAnswer"] = Relationship(
        back_populates="attempt",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )
    evaluation_result: Optional["EvaluationResult"] = Relationship(
        back_populates="attempt",
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "uselist": False}
    )


class AttemptAnswer(SQLModel, table=True):
    __tablename__ = "attempt_answers"

    id: Optional[int] = Field(default=None, primary_key=True)
    attempt_id: int = Field(foreign_key="exam_attempts.id", nullable=False, index=True)
    question_id: int = Field(foreign_key="questions.id", nullable=False, index=True)

    # Raw answer submitted by the student:
    # MCQ: option text
    # Short Answer: response text
    # Long Answer: response text
    # Numerical: numeric/text value
    answer_text: Optional[str] = Field(default=None)

    saved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    attempt: Optional[ExamAttempt] = Relationship(back_populates="answers")
    question: Optional["Question"] = Relationship()
