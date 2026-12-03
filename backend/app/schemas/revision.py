from datetime import datetime
from typing import Optional, List, Dict
from pydantic import BaseModel, Field


class RevisionSessionCreateRequest(BaseModel):
    topic_id: int
    source_type: str = "topic"  # topic, weak_area, mistake
    source_mistake_id: Optional[int] = None


class RevisionSectionRead(BaseModel):
    id: int
    revision_session_id: int
    section_type: str
    title: str
    content: str
    order: int


class UnderstandingCheckRead(BaseModel):
    id: int
    question_text: str
    options: List[str] = Field(default_factory=list)
    is_answered: bool = False
    student_answer: Optional[str] = None
    is_correct: Optional[bool] = None
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None


class UnderstandingCheckAnswerRequest(BaseModel):
    student_answer: str


class UnderstandingCheckAnswerResponse(BaseModel):
    check_id: int
    student_answer: str
    is_correct: bool
    correct_answer: str
    explanation: str


class PracticeQuestionStudentRead(BaseModel):
    id: int
    slot_index: int
    question_type: str
    marks: int
    question_text: str
    options: Optional[List[str]] = None


class PracticeQuestionResultRead(BaseModel):
    id: int
    slot_index: int
    question_type: str
    marks: int
    question_text: str
    options: Optional[List[str]] = None
    student_answer: Optional[str] = None
    correct_answer: str
    explanation: str
    awarded_marks: float
    max_marks: int
    outcome: str
    feedback: Optional[str] = None


class PracticeSubmitRequest(BaseModel):
    answers: Dict[str, str] = Field(default_factory=dict)
    # Mapping question_id (as str or int key) -> student_answer


class PracticeAttemptRead(BaseModel):
    id: int
    revision_session_id: int
    topic_id: int
    status: str  # in_progress, submitted
    total_questions: int
    total_marks: int
    obtained_marks: Optional[float] = None
    percentage: Optional[float] = None
    questions: List[PracticeQuestionStudentRead] = Field(default_factory=list)
    results: Optional[List[PracticeQuestionResultRead]] = None


class RevisionSessionRead(BaseModel):
    id: int
    student_id: int
    subject_id: int
    unit_id: int
    topic_id: int

    subject_name: Optional[str] = None
    unit_title: Optional[str] = None
    topic_title: Optional[str] = None

    source_type: str
    source_mistake_id: Optional[int] = None
    source_weak_area: bool = False
    status: str

    topic_summary: Optional[str] = None
    focus_points: List[str] = Field(default_factory=list)
    mistake_patterns: List[str] = Field(default_factory=list)
    exam_tips: List[str] = Field(default_factory=list)

    sections: List[RevisionSectionRead] = Field(default_factory=list)
    understanding_checks: List[UnderstandingCheckRead] = Field(default_factory=list)
    practice_attempt: Optional[PracticeAttemptRead] = None

    started_at: datetime
    completed_at: Optional[datetime] = None
    provenance: Optional[str] = "unknown"
    provider: Optional[str] = None
    model: Optional[str] = None
    created_at: datetime


class RevisionListItem(BaseModel):
    id: int
    subject_id: int
    unit_id: int
    topic_id: int
    topic_title: Optional[str] = None
    unit_title: Optional[str] = None
    source_type: str
    source_weak_area: bool = False
    status: str
    sections_count: int = 0
    started_at: datetime
    completed_at: Optional[datetime] = None
