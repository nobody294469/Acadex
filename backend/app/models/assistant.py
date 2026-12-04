from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class AssistantConversation(SQLModel, table=True):
    __tablename__ = "assistant_conversations"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="units.id", nullable=True, index=True)
    topic_id: Optional[int] = Field(default=None, foreign_key="topics.id", nullable=True, index=True)

    title: str = Field(default="New Study Conversation", nullable=False)
    grounding_mode: str = Field(default="syllabus_plus_selected_sources", nullable=False)
    selected_material_ids_json: Optional[str] = Field(default=None)
    context_summary: Optional[str] = Field(default=None)
    message_count: int = Field(default=0, nullable=False)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)


class AssistantMessage(SQLModel, table=True):
    __tablename__ = "assistant_messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    conversation_id: int = Field(foreign_key="assistant_conversations.id", nullable=False, index=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)

    role: str = Field(nullable=False)  # user | assistant
    content: str = Field(nullable=False)
    grounding_mode: str = Field(default="syllabus_plus_selected_sources", nullable=False)
    citations_json: Optional[str] = Field(default=None)
    grounding_warnings_json: Optional[str] = Field(default=None)
    follow_up_suggestions_json: Optional[str] = Field(default=None)

    visual_analysis_used: bool = Field(default=False, nullable=False)
    visual_locator_label: Optional[str] = Field(default=None)
    provenance: str = Field(default="unknown", nullable=False)
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)
    status: str = Field(default="completed", nullable=False)  # completed | failed
    error_message: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)
