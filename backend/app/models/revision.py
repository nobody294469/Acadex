from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING
from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.subject import Subject, Unit, Topic
    from app.models.mistake import Mistake


class RevisionSession(SQLModel, table=True):
    __tablename__ = "revision_sessions"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    unit_id: int = Field(foreign_key="units.id", nullable=False, index=True)
    topic_id: int = Field(foreign_key="topics.id", nullable=False, index=True)

    source_type: str = Field(default="topic", nullable=False, index=True)
    # Supported source types: topic, weak_area, mistake

    source_mistake_id: Optional[int] = Field(default=None, foreign_key="mistakes.id", index=True)
    source_weak_area: bool = Field(default=False, nullable=False)

    status: str = Field(default="in_progress", nullable=False, index=True)
    # Supported status: in_progress, completed

    topic_summary: Optional[str] = Field(default=None)
    focus_points_json: Optional[str] = Field(default=None)
    mistake_patterns_json: Optional[str] = Field(default=None)
    exam_tips_json: Optional[str] = Field(default=None)
    provenance: str = Field(default="unknown", nullable=False)  # ai_live, mock, unknown
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)

    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    student: Optional["Student"] = Relationship()
    subject: Optional["Subject"] = Relationship()
    unit: Optional["Unit"] = Relationship()
    topic: Optional["Topic"] = Relationship()
    source_mistake: Optional["Mistake"] = Relationship()

    sections: List["RevisionSection"] = Relationship(
        back_populates="revision_session",
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "order_by": "RevisionSection.order"}
    )
    understanding_checks: List["RevisionUnderstandingCheck"] = Relationship(
        back_populates="revision_session",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )
    practice_attempts: List["RevisionPracticeAttempt"] = Relationship(
        back_populates="revision_session",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )


class RevisionSection(SQLModel, table=True):
    __tablename__ = "revision_sections"

    id: Optional[int] = Field(default=None, primary_key=True)
    revision_session_id: int = Field(foreign_key="revision_sessions.id", nullable=False, index=True)

    section_type: str = Field(nullable=False, index=True)
    # Section types: core_concept, key_points, definitions, formulas, example, common_mistake, exam_tip

    title: str = Field(nullable=False)
    content: str = Field(nullable=False)
    order: int = Field(default=0, nullable=False)

    # Relationships
    revision_session: Optional[RevisionSession] = Relationship(back_populates="sections")


class RevisionUnderstandingCheck(SQLModel, table=True):
    __tablename__ = "revision_understanding_checks"

    id: Optional[int] = Field(default=None, primary_key=True)
    revision_session_id: int = Field(foreign_key="revision_sessions.id", nullable=False, index=True)

    question_text: str = Field(nullable=False)
    options_json: str = Field(nullable=False)
    correct_answer: str = Field(nullable=False)
    explanation: str = Field(nullable=False)

    student_answer: Optional[str] = Field(default=None)
    is_correct: Optional[bool] = Field(default=None)
    answered_at: Optional[datetime] = Field(default=None)

    # Relationships
    revision_session: Optional[RevisionSession] = Relationship(back_populates="understanding_checks")


class RevisionPracticeAttempt(SQLModel, table=True):
    __tablename__ = "revision_practice_attempts"

    id: Optional[int] = Field(default=None, primary_key=True)
    revision_session_id: int = Field(foreign_key="revision_sessions.id", nullable=False, index=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    topic_id: int = Field(foreign_key="topics.id", nullable=False, index=True)

    status: str = Field(default="in_progress", nullable=False, index=True)
    # in_progress, submitted

    total_questions: int = Field(default=0, nullable=False)
    total_marks: int = Field(default=0, nullable=False)
    obtained_marks: Optional[float] = Field(default=None)
    percentage: Optional[float] = Field(default=None)

    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = Field(default=None)

    # Relationships
    revision_session: Optional[RevisionSession] = Relationship(back_populates="practice_attempts")
    questions: List["RevisionPracticeQuestion"] = Relationship(
        back_populates="practice_attempt",
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "order_by": "RevisionPracticeQuestion.slot_index"}
    )
    answers: List["RevisionPracticeAnswer"] = Relationship(
        back_populates="practice_attempt",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"}
    )


class RevisionPracticeQuestion(SQLModel, table=True):
    __tablename__ = "revision_practice_questions"

    id: Optional[int] = Field(default=None, primary_key=True)
    practice_attempt_id: int = Field(foreign_key="revision_practice_attempts.id", nullable=False, index=True)

    slot_index: int = Field(nullable=False)
    question_type: str = Field(nullable=False)
    # mcq, short_answer, numerical

    marks: int = Field(nullable=False)
    question_text: str = Field(nullable=False)
    options_json: Optional[str] = Field(default=None)

    correct_answer: str = Field(nullable=False)
    explanation: str = Field(nullable=False)
    rubric_json: Optional[str] = Field(default=None)
    numerical_data_json: Optional[str] = Field(default=None)

    # Relationships
    practice_attempt: Optional[RevisionPracticeAttempt] = Relationship(back_populates="questions")


class RevisionPracticeAnswer(SQLModel, table=True):
    __tablename__ = "revision_practice_answers"

    id: Optional[int] = Field(default=None, primary_key=True)
    practice_attempt_id: int = Field(foreign_key="revision_practice_attempts.id", nullable=False, index=True)
    question_id: int = Field(foreign_key="revision_practice_questions.id", nullable=False, index=True)

    answer_text: Optional[str] = Field(default=None)
    awarded_marks: Optional[float] = Field(default=None)
    max_marks: int = Field(nullable=False)
    outcome: Optional[str] = Field(default=None)
    # correct, partial, incorrect, unanswered
    feedback: Optional[str] = Field(default=None)

    # Relationships
    practice_attempt: Optional[RevisionPracticeAttempt] = Relationship(back_populates="answers")
