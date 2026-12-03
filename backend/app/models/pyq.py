from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class PYQPaper(SQLModel, table=True):
    __tablename__ = "pyq_papers"

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)

    title: str = Field(nullable=False)
    resource_type: str = Field(default="previous_year_paper", nullable=False, index=True)
    source_description: Optional[str] = Field(default=None)
    teacher_or_source: Optional[str] = Field(default=None)
    original_filename: Optional[str] = Field(default=None)
    file_path: Optional[str] = Field(default=None)
    file_hash: Optional[str] = Field(default=None, index=True)
    source_type: str = Field(default="pasted_text", nullable=False)  # pdf, docx, pasted_text
    page_count: int = Field(default=1, nullable=False)

    # Optional university/exam metadata (never invented)
    exam_year: Optional[int] = Field(default=None, index=True)
    semester: Optional[str] = Field(default=None)
    exam_session: Optional[str] = Field(default=None)
    institution: Optional[str] = Field(default=None)
    course_branch: Optional[str] = Field(default=None)
    subject_code: Optional[str] = Field(default=None)
    syllabus_version: Optional[str] = Field(default=None)
    exam_type: Optional[str] = Field(default=None)
    duration_mins: Optional[int] = Field(default=None)

    # Marks breakdown
    max_attainable_marks: Optional[float] = Field(default=None)
    total_offered_marks: Optional[float] = Field(default=None)
    compulsory_marks: Optional[float] = Field(default=None)
    optional_marks: Optional[float] = Field(default=None)

    extraction_status: str = Field(default="pending", nullable=False, index=True)
    extraction_completeness: Optional[str] = Field(default=None)
    extraction_gaps_json: Optional[str] = Field(default=None)
    review_status: str = Field(default="unreviewed", nullable=False, index=True)
    error_message: Optional[str] = Field(default=None)
    raw_text_excerpt: Optional[str] = Field(default=None)

    provenance: str = Field(default="deterministic", nullable=False)
    provider: Optional[str] = Field(default=None)
    model: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PYQChoiceGroup(SQLModel, table=True):
    __tablename__ = "pyq_choice_groups"

    id: Optional[int] = Field(default=None, primary_key=True)
    paper_id: int = Field(foreign_key="pyq_papers.id", nullable=False, index=True)

    group_label: str = Field(nullable=False)
    instruction_text: Optional[str] = Field(default=None)
    rule_type: str = Field(default="all_compulsory", nullable=False)
    # all_compulsory, attempt_k_of_n, or_alternative, a_compulsory_b_or_c, ambiguous
    required_count: Optional[int] = Field(default=None)
    offered_count: Optional[int] = Field(default=None)
    marks_per_question: Optional[float] = Field(default=None)
    attainable_marks: Optional[float] = Field(default=None)
    is_ambiguous: bool = Field(default=False, nullable=False)


class PYQQuestion(SQLModel, table=True):
    __tablename__ = "pyq_questions"

    id: Optional[int] = Field(default=None, primary_key=True)
    paper_id: int = Field(foreign_key="pyq_papers.id", nullable=False, index=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    subject_id: int = Field(foreign_key="subjects.id", nullable=False, index=True)
    choice_group_id: Optional[int] = Field(default=None, foreign_key="pyq_choice_groups.id", nullable=True, index=True)

    question_number: str = Field(nullable=False)
    parent_question_number: Optional[str] = Field(default=None)

    original_text: str = Field(nullable=False)
    normalized_text: str = Field(nullable=False)
    text_fingerprint: str = Field(nullable=False, index=True)

    marks: Optional[float] = Field(default=None)
    source_page: Optional[int] = Field(default=None)
    source_excerpt: Optional[str] = Field(default=None)

    question_type: str = Field(default="short_answer", nullable=False, index=True)
    is_compulsory: bool = Field(default=True, nullable=False)
    has_diagram_dependency: bool = Field(default=False, nullable=False)
    missing_context_reason: Optional[str] = Field(default=None)
    is_out_of_syllabus: bool = Field(default=False, nullable=False)

    extraction_confidence: str = Field(default="medium", nullable=False)
    mapping_status: str = Field(default="unmapped", nullable=False, index=True)
    student_confirmed: bool = Field(default=False, nullable=False)

    # Saved AI-generated / source / student-edited suggested answer (strictly separate from original_text)
    suggested_answer_json: Optional[str] = Field(default=None)
    answer_provenance: Optional[str] = Field(default=None)
    answer_provider: Optional[str] = Field(default=None)
    answer_model: Optional[str] = Field(default=None)
    answer_is_edited: bool = Field(default=False, nullable=False)
    answer_source_type: Optional[str] = Field(default=None)
    practice_attempts_count: int = Field(default=0, nullable=False)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PYQTopicMapping(SQLModel, table=True):
    __tablename__ = "pyq_topic_mappings"

    id: Optional[int] = Field(default=None, primary_key=True)
    pyq_question_id: int = Field(foreign_key="pyq_questions.id", nullable=False, index=True)
    unit_id: Optional[int] = Field(default=None, foreign_key="units.id", nullable=True, index=True)
    topic_id: Optional[int] = Field(default=None, foreign_key="topics.id", nullable=True, index=True)

    is_primary: bool = Field(default=True, nullable=False)
    mapping_status: str = Field(default="unmapped", nullable=False)
    evidence_reason: Optional[str] = Field(default=None)
    source: str = Field(default="deterministic", nullable=False)  # deterministic, ai_suggested, manual


class PYQReviewRecord(SQLModel, table=True):
    __tablename__ = "pyq_review_records"

    id: Optional[int] = Field(default=None, primary_key=True)
    paper_id: int = Field(foreign_key="pyq_papers.id", nullable=False, index=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)

    action: str = Field(nullable=False)
    details_json: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
