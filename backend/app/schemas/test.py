from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class TestScope(str, Enum):
    ENTIRE_SYLLABUS = "entire_syllabus"
    SELECT_UNITS = "select_units"
    SELECT_TOPICS = "select_topics"


class TestDifficulty(str, Enum):
    __test__ = False
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class QuestionType(str, Enum):
    MCQ = "mcq"
    SHORT_ANSWER = "short_answer"
    LONG_ANSWER = "long_answer"
    NUMERICAL = "numerical"


class QuestionEmphasis(str, Enum):
    BALANCED = "balanced"
    CONCEPTUAL = "conceptual"
    NUMERICAL_PROBLEM_SOLVING = "numerical_problem_solving"
    APPLICATION = "application"
    THEORY_DESCRIPTIVE = "theory_descriptive"


class TestStatus(str, Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    PAUSED = "paused"
    SUBMITTED = "submitted"
    AUTO_SUBMITTED = "auto_submitted"


# --- Configuration Schemas ---

class QuestionTypeConfig(BaseModel):
    question_type: QuestionType
    question_count: int = Field(gt=0, description="Number of questions for this type")
    marks_per_question: int = Field(gt=0, description="Marks awarded for each question of this type")

    @property
    def total_marks(self) -> int:
        return self.question_count * self.marks_per_question


class TestConfigureRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200, description="Optional custom title for the test")
    scope: TestScope
    selected_unit_ids: List[int] = Field(default_factory=list, description="Unit IDs if scope is select_units")
    selected_topic_ids: List[int] = Field(default_factory=list, description="Topic IDs if scope is select_topics or topic-filtered within select_units")
    difficulty: TestDifficulty
    question_types: List[QuestionTypeConfig] = Field(min_length=1, description="Selected question types and per-type distributions")
    time_limit_mins: int = Field(gt=0, description="Test time limit in minutes")
    question_emphasis: QuestionEmphasis = Field(
        default=QuestionEmphasis.BALANCED,
        description="Optional emphasis preference independent of difficulty",
    )
    custom_instruction: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional student customization instructions",
    )
    grounding_mode: Literal["syllabus_only", "selected_sources", "syllabus_plus_selected_sources"] = "syllabus_only"
    selected_material_ids: Optional[List[int]] = None


# --- Distribution Plan Schemas ---

class TypeUnitAllocation(BaseModel):
    unit_id: int
    unit_title: str
    unit_order: int
    question_count: int
    marks: int


class QuestionTypeDistribution(BaseModel):
    question_type: QuestionType
    question_count: int
    marks_per_question: int
    total_marks: int
    unit_allocations: List[TypeUnitAllocation]


class UnitTypeAllocation(BaseModel):
    question_type: QuestionType
    question_count: int
    marks_per_question: int
    marks: int


class UnitDistributionSummary(BaseModel):
    unit_id: int
    unit_title: str
    unit_order: int
    total_questions: int
    total_marks: int
    type_breakdown: List[UnitTypeAllocation]


class PlannedTopicSlot(BaseModel):
    slot_index: int
    unit_id: int
    unit_title: str
    topic_id: int
    topic_title: str
    question_type: QuestionType
    difficulty: TestDifficulty
    marks: int


class TestDistributionPlan(BaseModel):
    total_questions: int
    total_marks: int
    eligible_unit_ids: List[int]
    selected_topic_ids: List[int] = Field(default_factory=list)
    by_question_type: List[QuestionTypeDistribution]
    by_unit: List[UnitDistributionSummary]
    planned_slots: List[PlannedTopicSlot] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


# --- Read Schemas ---

class TestRead(BaseModel):
    id: int
    student_id: int
    subject_id: int
    title: str
    status: str
    generation_status: str = "not_started"
    scope: str
    difficulty: str
    time_limit_mins: int
    total_questions: int
    total_marks: int
    is_archived: bool = False
    provenance: Optional[str] = "unknown"
    provider: Optional[str] = None
    model: Optional[str] = None
    grounding_mode: str = "syllabus_only"
    selected_material_ids: List[int] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_warnings: List[str] = Field(default_factory=list)
    question_emphasis: QuestionEmphasis = QuestionEmphasis.BALANCED
    custom_instruction: Optional[str] = None
    customization_warnings: List[str] = Field(default_factory=list)
    configuration: TestConfigureRequest
    distribution_plan: TestDistributionPlan
    created_at: datetime
    updated_at: datetime


class TestListItem(BaseModel):
    id: int
    subject_id: int
    title: str
    status: str
    generation_status: str = "not_started"
    scope: str
    difficulty: str
    time_limit_mins: int
    total_questions: int
    total_marks: int
    created_at: datetime
    is_archived: bool = False
    # Derived attempt/lifecycle info for rich library cards
    attempt_id: Optional[int] = None
    attempt_status: Optional[str] = None  # in_progress, paused, submitted, auto_submitted
    obtained_marks: Optional[float] = None
    percentage: Optional[float] = None


class TestHistoryItem(BaseModel):
    attempt_id: int
    test_id: int
    test_title: str
    subject_id: int
    difficulty: str
    scope: str
    status: str  # in_progress, paused, submitted, auto_submitted
    submission_mode: str  # manual, auto_submitted, in_progress
    total_questions: int
    total_marks: int
    time_limit_mins: int
    started_at: datetime
    submitted_at: Optional[datetime] = None
    time_taken_seconds: Optional[int] = None
    obtained_marks: Optional[float] = None
    percentage: Optional[float] = None
    evaluation_status: str  # not_evaluated, evaluating, completed, failed
    correct_count: Optional[int] = None
    partial_count: Optional[int] = None
    incorrect_count: Optional[int] = None
