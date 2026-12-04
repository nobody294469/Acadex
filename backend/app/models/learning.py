from datetime import datetime, timezone
from typing import Optional, List, TYPE_CHECKING
from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.student import Student
    from app.models.subject import Topic


class LearningSession(SQLModel, table=True):
    __tablename__ = "learning_sessions"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    topic_id: int = Field(foreign_key="topics.id", nullable=False, index=True)
    mode: str = Field(default="simple", nullable=False)
    explanation: Optional[str] = Field(default=None)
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
    messages: List["LearningMessage"] = Relationship(
        back_populates="session",
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "order_by": "LearningMessage.created_at"}
    )
    checks: List["UnderstandingCheck"] = Relationship(
        back_populates="session",
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "order_by": "UnderstandingCheck.created_at"}
    )


class LearningMessage(SQLModel, table=True):
    __tablename__ = "learning_messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="learning_sessions.id", nullable=False, index=True)
    role: str = Field(nullable=False)  # "user" or "assistant"
    content: str = Field(nullable=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Relationships
    session: Optional[LearningSession] = Relationship(back_populates="messages")


class UnderstandingCheck(SQLModel, table=True):
    __tablename__ = "understanding_checks"

    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="learning_sessions.id", nullable=False, index=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    topic_id: int = Field(foreign_key="topics.id", nullable=False, index=True)
    question: str = Field(nullable=False)
    options_json: Optional[str] = Field(default=None)  # JSON-encoded array of options
    correct_answer: str = Field(nullable=False)
    student_answer: Optional[str] = Field(default=None)
    is_correct: Optional[bool] = Field(default=None)
    feedback: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    answered_at: Optional[datetime] = Field(default=None)

    # Relationships
    session: Optional[LearningSession] = Relationship(back_populates="checks")
