from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING
from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.attempt import ExamAttempt
    from app.models.question import Question


class EvaluationResult(SQLModel, table=True):
    __tablename__ = "evaluation_results"

    id: Optional[int] = Field(default=None, primary_key=True)
    attempt_id: int = Field(foreign_key="exam_attempts.id", nullable=False, unique=True, index=True)
    test_id: int = Field(foreign_key="tests.id", nullable=False, index=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)

    evaluation_status: str = Field(default="completed", nullable=False, index=True)
    # Statuses: not_evaluated, evaluating, completed, failed

    total_marks: int = Field(nullable=False)
    obtained_marks: float = Field(nullable=False)
    percentage: float = Field(nullable=False)
    total_questions: int = Field(nullable=False)
    answered_questions: int = Field(nullable=False)

    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    error_message: Optional[str] = Field(default=None)
    provenance: str = Field(default="unknown", nullable=False)  # ai_live, mock, unknown
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    attempt: Optional["ExamAttempt"] = Relationship(back_populates="evaluation_result")
    question_evaluations: List["QuestionEvaluation"] = Relationship(
        back_populates="evaluation_result",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )


class QuestionEvaluation(SQLModel, table=True):
    __tablename__ = "question_evaluations"

    id: Optional[int] = Field(default=None, primary_key=True)
    evaluation_result_id: int = Field(foreign_key="evaluation_results.id", nullable=False, index=True)
    attempt_id: int = Field(foreign_key="exam_attempts.id", nullable=False, index=True)
    question_id: int = Field(foreign_key="questions.id", nullable=False, index=True)

    awarded_marks: float = Field(nullable=False)
    max_marks: int = Field(nullable=False)
    outcome: str = Field(nullable=False)
    # Outcome: correct, partial, incorrect, unanswered

    evaluator_type: str = Field(nullable=False)
    # Evaluator: deterministic_mcq, deterministic_numerical, ai_semantic_short, ai_semantic_long, unanswered

    student_answer: Optional[str] = Field(default=None)
    feedback: Optional[str] = Field(default=None)
    missing_points_json: Optional[str] = Field(default=None)
    rubric_breakdown_json: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    evaluation_result: Optional[EvaluationResult] = Relationship(back_populates="question_evaluations")
    question: Optional["Question"] = Relationship()
