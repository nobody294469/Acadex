from datetime import datetime, timezone
from typing import List, Optional
from sqlmodel import Field, Relationship, SQLModel


class StudyGuide(SQLModel, table=True):
    __tablename__ = "study_guides"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    material_type: str = Field(default="learn_guide", nullable=False, index=True)  # learn_guide | notes_guide
    title: str = Field(nullable=False)
    scope_type: str = Field(default="unit", nullable=False)  # single_topic | multi_topic | unit | subject
    scope_snapshot_json: str = Field(default="{}", nullable=False)

    study_purpose: str = Field(default="learn_from_scratch", nullable=False)
    format_or_mode: str = Field(default="detailed", nullable=False)
    detail_level: str = Field(default="standard", nullable=False)
    study_time_minutes: Optional[int] = Field(default=None)
    custom_instruction: Optional[str] = Field(default=None)

    status: str = Field(default="planned", nullable=False, index=True)
    total_sections: int = Field(default=0, nullable=False)
    completed_sections: int = Field(default=0, nullable=False)
    is_edited: bool = Field(default=False, nullable=False)

    provenance: str = Field(default="unknown", nullable=False)
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)

    grounding_mode: str = Field(default="syllabus_only", nullable=False)
    selected_material_ids_json: Optional[str] = Field(default=None)
    citations_json: Optional[str] = Field(default=None)
    grounding_warnings_json: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    sections: List["StudyGuideSection"] = Relationship(
        back_populates="guide",
        sa_relationship_kwargs={
            "cascade": "all, delete-orphan",
            "order_by": "StudyGuideSection.section_order",
        },
    )


class StudyGuideSection(SQLModel, table=True):
    __tablename__ = "study_guide_sections"

    id: Optional[int] = Field(default=None, primary_key=True)
    guide_id: int = Field(foreign_key="study_guides.id", nullable=False, index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="units.id", nullable=True)
    unit_title: str = Field(nullable=False)
    section_order: int = Field(default=1, nullable=False)
    title: str = Field(nullable=False)

    topic_ids_json: str = Field(default="[]", nullable=False)
    topic_titles_json: str = Field(default="[]", nullable=False)

    status: str = Field(default="pending", nullable=False)  # pending | running | completed | reused | failed | cancelled
    content_json: Optional[str] = Field(default=None)

    source_note_id: Optional[int] = Field(default=None)
    source_learning_session_id: Optional[int] = Field(default=None)
    is_edited: bool = Field(default=False, nullable=False)

    provenance: str = Field(default="unknown", nullable=False)
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)

    grounding_mode: str = Field(default="syllabus_only", nullable=False)
    selected_material_ids_json: Optional[str] = Field(default=None)
    citations_json: Optional[str] = Field(default=None)
    grounding_warnings_json: Optional[str] = Field(default=None)
    error_message: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    guide: Optional[StudyGuide] = Relationship(back_populates="sections")


class GenerationJob(SQLModel, table=True):
    __tablename__ = "generation_jobs"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    guide_id: int = Field(foreign_key="study_guides.id", nullable=False, index=True)

    status: str = Field(default="planned", nullable=False, index=True)
    plan_json: str = Field(default="{}", nullable=False)

    call_budget: int = Field(default=10, nullable=False)
    calls_used: int = Field(default=0, nullable=False)
    token_budget: int = Field(default=20000, nullable=False)
    tokens_used: int = Field(default=0, nullable=False)

    reused_sections: int = Field(default=0, nullable=False)
    completed_sections: int = Field(default=0, nullable=False)
    total_sections: int = Field(default=0, nullable=False)
    cancel_requested: bool = Field(default=False, nullable=False)
    error_message: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StudyGuideMessage(SQLModel, table=True):
    __tablename__ = "study_guide_messages"

    id: Optional[int] = Field(default=None, primary_key=True)
    guide_id: int = Field(foreign_key="study_guides.id", nullable=False, index=True)
    section_id: Optional[int] = Field(default=None, foreign_key="study_guide_sections.id", nullable=True)
    topic_id: Optional[int] = Field(default=None, foreign_key="topics.id", nullable=True)
    role: str = Field(nullable=False)  # user | assistant
    action_type: Optional[str] = Field(default=None)
    content: str = Field(nullable=False)
    provenance: str = Field(default="unknown", nullable=False)
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)

    grounding_mode: str = Field(default="syllabus_only", nullable=False)
    selected_material_ids_json: Optional[str] = Field(default=None)
    citations_json: Optional[str] = Field(default=None)
    grounding_warnings_json: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
