from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel


class TopicProgressToggleRequest(BaseModel):
    studied: bool = True


class TopicProgressItem(BaseModel):
    topic_id: int
    unit_id: int
    subject_id: int
    title: str
    order: int
    learning_status: str
    is_marked_studied: bool
    marked_studied_at: Optional[datetime] = None
    has_learning_session: bool = False
    has_notes: bool = False
    has_revision: bool = False
    has_assessments: bool = False
    total_evaluated_questions: int = 0
    accuracy_percentage: Optional[float] = None
    score_percentage: Optional[float] = None
    mistake_count: int = 0
    is_weak: bool = False
    revised_since_weak_eval: bool = False
    evidence_level: str = "unassessed"  # unassessed | insufficient_evidence | assessed
    revision_due: bool = False
    revision_due_reason: Optional[str] = None
    improvement_status: str = "not_applicable"  # not_applicable | needs_revision | needs_retest | improved | stable
    last_revised_at: Optional[datetime] = None
    last_activity_at: Optional[datetime] = None


class UnitProgressSummary(BaseModel):
    unit_id: int
    subject_id: int
    title: str
    order: int
    total_topics: int
    studied_topics: int
    practiced_topics: int
    proficient_topics: int
    needs_revision_topics: int
    not_started_topics: int
    coverage_percentage: float
    has_assessments: bool
    assessment_proficiency_percentage: Optional[float] = None
    topics: List[TopicProgressItem] = []


class SubjectProgressSummary(BaseModel):
    subject_id: int
    name: str
    description: Optional[str] = None
    total_units: int
    total_topics: int
    studied_topics: int
    practiced_topics: int
    proficient_topics: int
    needs_revision_topics: int
    not_started_topics: int
    coverage_percentage: float
    has_assessments: bool
    assessment_proficiency_percentage: Optional[float] = None
    completed_tests_count: int = 0
    weak_topics_count: int = 0
    open_mistakes_count: int = 0
    assessed_topics_count: int = 0
    unassessed_topics_count: int = 0
    topics_due_for_revision_count: int = 0
    incomplete_resources_count: int = 0
    last_activity_at: Optional[datetime] = None
    units: List[UnitProgressSummary] = []
    recommendations: List["StudyRecommendationItem"] = []


class ContinueLearningItem(BaseModel):
    subject_id: int
    subject_name: str
    unit_id: Optional[int] = None
    unit_title: Optional[str] = None
    topic_id: Optional[int] = None
    topic_title: Optional[str] = None
    test_id: Optional[int] = None
    attempt_id: Optional[int] = None
    action_type: str
    target_tab: str
    label: str
    reason: str
    timestamp: Optional[datetime] = None


class WeakTopicAlertItem(BaseModel):
    topic_id: int
    topic_title: str
    unit_id: int
    unit_title: str
    subject_id: int
    subject_name: str
    score_percentage: float
    accuracy_percentage: float
    mistake_count: int
    total_evaluated_questions: int
    weak_reasons: List[str] = []
    revised_since_weak_eval: bool = False
    recommended_action: str


class StudyRecommendationItem(BaseModel):
    recommendation_id: str
    priority: int
    category: str
    title: str
    reason: str
    subject_id: Optional[int] = None
    subject_name: Optional[str] = None
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    test_id: Optional[int] = None
    target_tab: str = "overview"
    cta_label: str
    estimated_minutes: int = 15


class RecentExamPoint(BaseModel):
    test_id: int
    attempt_id: int
    test_title: str
    subject_id: int
    subject_name: str
    difficulty: str
    percentage: float
    obtained_marks: float
    total_marks: int
    evaluated_at: datetime


class ExamAnalyticsSummary(BaseModel):
    total_completed_tests: int
    total_attempts: int
    average_percentage: Optional[float] = None
    best_percentage: Optional[float] = None
    latest_percentage: Optional[float] = None
    score_trend: str = "insufficient_data"  # improving, declining, stable, insufficient_data
    recent_exams: List[RecentExamPoint] = []
    difficulty_breakdown: Dict[str, float] = {}
    subject_averages: Dict[str, float] = {}


class ActivityTimelineItem(BaseModel):
    id: str
    activity_type: str
    title: str
    description: Optional[str] = None
    subject_id: Optional[int] = None
    subject_name: Optional[str] = None
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    entity_type: Optional[str] = None
    entity_id: Optional[int] = None
    source_origin: str = "recorded"
    timestamp: datetime


class PaginatedActivityResponse(BaseModel):
    items: List[ActivityTimelineItem]
    total: int
    limit: int
    offset: int
    has_more: bool


class DashboardOverviewResponse(BaseModel):
    student_name: str
    total_subjects: int
    total_topics: int
    studied_topics: int
    overall_coverage_percentage: float
    has_any_assessments: bool
    overall_assessment_percentage: Optional[float] = None
    total_completed_tests: int
    total_weak_topics: int
    continue_learning: Optional[ContinueLearningItem] = None
    subjects: List[SubjectProgressSummary] = []
    weak_topics: List[WeakTopicAlertItem] = []
    recommendations: List[StudyRecommendationItem] = []
    exam_analytics: ExamAnalyticsSummary
    recent_activity: List[ActivityTimelineItem] = []
