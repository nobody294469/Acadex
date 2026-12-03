from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from app.core.mistake_constants import MistakeType


class MistakeRead(BaseModel):
    id: int
    student_id: int
    subject_id: int
    test_id: int
    attempt_id: int
    question_id: int
    unit_id: int
    primary_topic_id: int
    source_evaluation_id: Optional[int] = None

    question_type: str
    difficulty: str

    max_marks: int
    awarded_marks: float
    marks_lost: float

    outcome: str
    mistake_type: MistakeType

    student_answer: Optional[str] = None
    correct_answer_snapshot: Optional[str] = None
    reference_answer_snapshot: Optional[str] = None
    explanation_snapshot: Optional[str] = None
    missing_points: List[str] = Field(default_factory=list)
    feedback_snapshot: Optional[str] = None

    # Contextual metadata
    subject_name: Optional[str] = None
    unit_title: Optional[str] = None
    topic_title: Optional[str] = None
    test_title: Optional[str] = None
    question_text: Optional[str] = None

    created_at: datetime
    updated_at: datetime


class MistakeListItem(BaseModel):
    id: int
    student_id: int
    subject_id: int
    test_id: int
    attempt_id: int
    question_id: int
    unit_id: int
    primary_topic_id: int

    unit_title: Optional[str] = None
    topic_title: Optional[str] = None
    test_title: Optional[str] = None
    question_text: Optional[str] = None

    question_type: str
    difficulty: str
    max_marks: int
    awarded_marks: float
    marks_lost: float
    outcome: str
    mistake_type: MistakeType

    feedback_snapshot: Optional[str] = None
    created_at: datetime


class MistakeSyncResponse(BaseModel):
    attempt_id: int
    synced_mistakes_count: int
    message: str


class MistakeBankTopicItem(BaseModel):
    topic_id: int
    topic_title: str
    unit_id: int
    unit_title: str
    mistake_count: int
    tests_count: int
    last_mistake_at: datetime
    mistakes: List[MistakeListItem] = Field(default_factory=list)


class MistakeBankResponse(BaseModel):
    subject_id: int
    total_mistakes: int
    total_topics_affected: int
    topics: List[MistakeBankTopicItem] = Field(default_factory=list)


class WeakAreaTopicItem(BaseModel):
    topic_id: int
    topic_title: str
    unit_id: int
    unit_title: str

    total_questions_attempted: int
    total_questions_evaluated: int
    correct_count: int
    incorrect_count: int
    partial_count: int
    unanswered_count: int
    mistake_count: int

    total_marks_available: int
    total_marks_obtained: float
    total_marks_lost: float

    accuracy_percentage: float
    score_percentage: float
    marks_lost_percentage: float

    is_weak_area: bool
    insufficient_evidence: bool
    reasons: List[str] = Field(default_factory=list)


class SubjectWeakAreasResponse(BaseModel):
    subject_id: int
    subject_name: str
    total_topics_analyzed: int
    weak_areas_count: int
    insufficient_evidence_count: int
    topics: List[WeakAreaTopicItem] = Field(default_factory=list)
