from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel
from sqlalchemy import UniqueConstraint


class TopicLearningStatus:
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    EXPLICITLY_STUDIED = "explicitly_studied"
    PRACTICED = "practiced"
    NEEDS_REVISION = "needs_revision"
    DEMONSTRATED_PROFICIENCY = "demonstrated_proficiency"


class StudentActivity(SQLModel, table=True):
    __tablename__ = "student_activities"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: Optional[int] = Field(default=None, foreign_key="subjects.id", nullable=True, index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="units.id", nullable=True, index=True)
    topic_id: Optional[int] = Field(default=None, foreign_key="topics.id", nullable=True, index=True)

    activity_type: str = Field(nullable=False, index=True)
    entity_type: Optional[str] = Field(default=None)
    entity_id: Optional[int] = Field(default=None)

    title: str = Field(nullable=False)
    description: Optional[str] = Field(default=None)
    source_origin: str = Field(default="recorded", nullable=False)
    dedupe_key: Optional[str] = Field(default=None, index=True)
    metadata_json: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)


class TopicProgress(SQLModel, table=True):
    __tablename__ = "topic_progress"
    __table_args__ = (
        UniqueConstraint("student_id", "topic_id", name="uq_topic_progress_student_topic"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    unit_id: int = Field(foreign_key="units.id", nullable=False, index=True)
    topic_id: int = Field(foreign_key="topics.id", nullable=False, index=True)

    learning_status: str = Field(default=TopicLearningStatus.NOT_STARTED, nullable=False, index=True)
    is_marked_studied: bool = Field(default=False, nullable=False)
    marked_studied_at: Optional[datetime] = Field(default=None)

    has_learning_session: bool = Field(default=False, nullable=False)
    has_notes: bool = Field(default=False, nullable=False)
    has_revision: bool = Field(default=False, nullable=False)

    last_revised_at: Optional[datetime] = Field(default=None)
    last_activity_at: Optional[datetime] = Field(default=None, index=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
