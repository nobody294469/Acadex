from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING
from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import UniqueConstraint

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.subject import Subject, Unit, Topic
    from app.models.test import Test
    from app.models.question import Question
    from app.models.attempt import ExamAttempt
    from app.models.evaluation import QuestionEvaluation


class Mistake(SQLModel, table=True):
    __tablename__ = "mistakes"
    __table_args__ = (
        UniqueConstraint("attempt_id", "question_id", name="uq_mistake_attempt_question"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    test_id: int = Field(foreign_key="tests.id", nullable=False, index=True)
    attempt_id: int = Field(foreign_key="exam_attempts.id", nullable=False, index=True)
    question_id: int = Field(foreign_key="questions.id", nullable=False, index=True)

    unit_id: int = Field(foreign_key="units.id", nullable=False, index=True)
    primary_topic_id: int = Field(foreign_key="topics.id", nullable=False, index=True)

    source_evaluation_id: Optional[int] = Field(default=None, foreign_key="question_evaluations.id", index=True)

    question_type: str = Field(nullable=False, index=True)
    difficulty: str = Field(nullable=False, index=True)

    max_marks: int = Field(nullable=False)
    awarded_marks: float = Field(nullable=False)
    marks_lost: float = Field(nullable=False)

    outcome: str = Field(nullable=False, index=True)
    # Outcome: incorrect, partial, unanswered
    mistake_type: str = Field(nullable=False, index=True)
    # MistakeType: incorrect, partially_correct, unanswered

    student_answer: Optional[str] = Field(default=None)
    correct_answer_snapshot: Optional[str] = Field(default=None)
    reference_answer_snapshot: Optional[str] = Field(default=None)
    explanation_snapshot: Optional[str] = Field(default=None)
    missing_points_json: Optional[str] = Field(default=None)
    feedback_snapshot: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    student: Optional["Student"] = Relationship()
    subject: Optional["Subject"] = Relationship()
    unit: Optional["Unit"] = Relationship()
    primary_topic: Optional["Topic"] = Relationship()
    test: Optional["Test"] = Relationship()
    attempt: Optional["ExamAttempt"] = Relationship()
    question: Optional["Question"] = Relationship()
    source_evaluation: Optional["QuestionEvaluation"] = Relationship()
