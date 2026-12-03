from datetime import datetime
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field

MappingStatus = Literal["exact_match", "related", "partial_match", "out_of_syllabus", "uncertain", "unmapped"]
RuleType = Literal["all_compulsory", "attempt_k_of_n", "or_alternative", "a_compulsory_b_or_c", "ambiguous"]
ResourceType = Literal[
    "previous_year_paper",
    "teacher_question_bank",
    "important_questions",
    "model_paper",
    "assignment",
    "other_practice",
]


class PYQPaperCreateText(BaseModel):
    subject_id: int
    title: str = Field(..., min_length=1, max_length=200)
    raw_text: str = Field(..., min_length=15, max_length=120000)
    resource_type: ResourceType = "previous_year_paper"
    source_description: Optional[str] = Field(default=None, max_length=500)
    teacher_or_source: Optional[str] = Field(default=None, max_length=200)
    exam_year: Optional[int] = Field(default=None, ge=1950, le=2100)
    semester: Optional[str] = Field(default=None, max_length=60)
    exam_session: Optional[str] = Field(default=None, max_length=80)
    institution: Optional[str] = Field(default=None, max_length=160)
    course_branch: Optional[str] = Field(default=None, max_length=120)
    subject_code: Optional[str] = Field(default=None, max_length=40)
    syllabus_version: Optional[str] = Field(default=None, max_length=60)
    exam_type: Optional[str] = Field(default=None, max_length=60)
    duration_mins: Optional[int] = Field(default=None, ge=10, le=600)


class PYQPaperUpdateMeta(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    resource_type: Optional[ResourceType] = None
    source_description: Optional[str] = Field(default=None, max_length=500)
    teacher_or_source: Optional[str] = Field(default=None, max_length=200)
    exam_year: Optional[int] = Field(default=None, ge=1950, le=2100)
    semester: Optional[str] = Field(default=None, max_length=60)
    exam_session: Optional[str] = Field(default=None, max_length=80)
    institution: Optional[str] = Field(default=None, max_length=160)
    course_branch: Optional[str] = Field(default=None, max_length=120)
    subject_code: Optional[str] = Field(default=None, max_length=40)
    syllabus_version: Optional[str] = Field(default=None, max_length=60)
    exam_type: Optional[str] = Field(default=None, max_length=60)
    duration_mins: Optional[int] = Field(default=None, ge=10, le=600)
    max_attainable_marks: Optional[float] = Field(default=None, ge=0)


class PYQChoiceGroupRead(BaseModel):
    id: int
    paper_id: int
    group_label: str
    instruction_text: Optional[str] = None
    rule_type: str
    required_count: Optional[int] = None
    offered_count: Optional[int] = None
    marks_per_question: Optional[float] = None
    attainable_marks: Optional[float] = None
    is_ambiguous: bool


class PYQTopicMappingRead(BaseModel):
    id: int
    pyq_question_id: int
    unit_id: Optional[int] = None
    unit_title: Optional[str] = None
    topic_id: Optional[int] = None
    topic_title: Optional[str] = None
    is_primary: bool
    mapping_status: str
    evidence_reason: Optional[str] = None
    source: str


class PYQSuggestedAnswerOutput(BaseModel):
    answer_style: str = "exam_ready"
    summary: str
    key_points: List[str] = Field(default_factory=list)
    full_answer: str
    formulas_used: List[str] = Field(default_factory=list)
    diagram_note: Optional[str] = None
    insufficient_data: bool = False
    insufficient_data_reason: Optional[str] = None


class PYQQuestionRead(BaseModel):
    id: int
    paper_id: int
    paper_title: Optional[str] = None
    resource_type: str = "previous_year_paper"
    teacher_or_source: Optional[str] = None
    exam_year: Optional[int] = None
    exam_session: Optional[str] = None
    subject_id: int
    choice_group_id: Optional[int] = None
    question_number: str
    parent_question_number: Optional[str] = None
    original_text: str
    marks: Optional[float] = None
    source_page: Optional[int] = None
    source_excerpt: Optional[str] = None
    question_type: str
    is_compulsory: bool
    has_diagram_dependency: bool
    missing_context_reason: Optional[str] = None
    is_out_of_syllabus: bool
    extraction_confidence: str
    mapping_status: str
    student_confirmed: bool
    mappings: List[PYQTopicMappingRead] = []
    has_saved_answer: bool = False
    suggested_answer: Optional[PYQSuggestedAnswerOutput] = None
    answer_provenance: Optional[str] = None
    answer_provider: Optional[str] = None
    answer_model: Optional[str] = None
    answer_is_edited: bool = False
    answer_source_type: Optional[str] = None
    practice_attempts_count: int = 0
    duplicate_count: int = 1


class PYQPaperSummary(BaseModel):
    id: int
    subject_id: int
    title: str
    resource_type: str = "previous_year_paper"
    source_description: Optional[str] = None
    teacher_or_source: Optional[str] = None
    original_filename: Optional[str] = None
    source_type: str
    page_count: int
    exam_year: Optional[int] = None
    semester: Optional[str] = None
    exam_session: Optional[str] = None
    institution: Optional[str] = None
    course_branch: Optional[str] = None
    subject_code: Optional[str] = None
    syllabus_version: Optional[str] = None
    exam_type: Optional[str] = None
    duration_mins: Optional[int] = None
    max_attainable_marks: Optional[float] = None
    total_offered_marks: Optional[float] = None
    compulsory_marks: Optional[float] = None
    optional_marks: Optional[float] = None
    extraction_status: str
    extraction_completeness: Optional[str] = None
    extraction_gaps: List[str] = []
    review_status: str
    error_message: Optional[str] = None
    provenance: str
    question_count: int = 0
    confirmed_question_count: int = 0
    created_at: datetime
    updated_at: datetime


class PYQPaperDetail(PYQPaperSummary):
    raw_text_excerpt: Optional[str] = None
    choice_groups: List[PYQChoiceGroupRead] = []
    questions: List[PYQQuestionRead] = []


class PYQQuestionCreate(BaseModel):
    question_number: str = Field(default="Q1", min_length=1, max_length=24)
    original_text: str = Field(..., min_length=5, max_length=4000)
    marks: Optional[float] = Field(default=None, ge=0)
    question_type: str = "short_answer"
    has_diagram_dependency: bool = False
    missing_context_reason: Optional[str] = Field(default=None, max_length=400)


class PYQQuestionUpdate(BaseModel):
    question_number: Optional[str] = None
    original_text: Optional[str] = None
    marks: Optional[float] = Field(default=None, ge=0)
    question_type: Optional[str] = None
    is_compulsory: Optional[bool] = None
    is_out_of_syllabus: Optional[bool] = None
    has_diagram_dependency: Optional[bool] = None
    missing_context_reason: Optional[str] = Field(default=None, max_length=400)


class PYQMappingItemInput(BaseModel):
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    is_primary: bool = True
    mapping_status: MappingStatus = "exact_match"
    evidence_reason: Optional[str] = None


class PYQMappingUpdate(BaseModel):
    is_out_of_syllabus: bool = False
    mappings: List[PYQMappingItemInput] = []


class PYQSplitRequest(BaseModel):
    split_index: int = Field(..., ge=5)
    second_question_number: str = Field(..., min_length=1, max_length=20)
    first_marks: Optional[float] = None
    second_marks: Optional[float] = None


class PYQMergeRequest(BaseModel):
    target_question_id: int


class PYQAnswerRequest(BaseModel):
    answer_style: Literal["short", "five_mark", "ten_mark", "numerical", "algorithm", "comparison", "diagram", "revision_notes"] = "five_mark"
    regenerate: bool = False
    custom_instruction: Optional[str] = Field(default=None, max_length=400)


class PYQAnswerUpdateRequest(BaseModel):
    summary: str = Field(..., min_length=1, max_length=800)
    key_points: List[str] = Field(default_factory=list)
    full_answer: str = Field(..., min_length=1, max_length=12000)
    formulas_used: List[str] = Field(default_factory=list)


class PYQBulkAnswerRequest(BaseModel):
    subject_id: int
    question_ids: List[int] = Field(..., min_length=1, max_length=30)
    answer_style: Literal["short", "five_mark", "ten_mark", "numerical", "algorithm", "comparison", "diagram", "revision_notes"] = "five_mark"
    regenerate: bool = False
    custom_instruction: Optional[str] = Field(default=None, max_length=400)
    simulate_quota_after: Optional[int] = Field(default=None, ge=0)


class PYQBulkAnswerPlanResponse(BaseModel):
    total_selected: int
    eligible_count: int
    reused_saved_count: int
    skipped_missing_context_count: int
    skipped_edited_count: int
    new_generation_count: int
    estimated_calls: int
    estimated_tokens: int
    warnings: List[str] = []


class PYQBulkAnswerExecuteResponse(BaseModel):
    status: Literal["completed", "paused_quota", "partially_completed"]
    total_selected: int
    completed_count: int
    reused_count: int
    skipped_count: int
    failed_count: int
    remaining_question_ids: List[int] = []
    warnings: List[str] = []


class PYQPracticeGenerateRequest(BaseModel):
    subject_id: int
    question_ids: List[int] = Field(..., min_length=1, max_length=20)
    title: Optional[str] = None
    time_limit_mins: int = Field(default=30, ge=5, le=180)
    practice_mode: Literal["source_questions", "ai_generated_guided"] = "source_questions"
    default_marks_per_question: int = Field(default=5, ge=1, le=25)


class TopicFrequencyItem(BaseModel):
    topic_id: int
    topic_title: str
    unit_id: int
    unit_title: str
    occurrence_count: int
    distinct_paper_count: int
    total_confirmed_papers: int
    historical_paper_frequency_pct: float
    attributed_marks: float


class UnitFrequencyItem(BaseModel):
    unit_id: int
    unit_title: str
    occurrence_count: int
    distinct_paper_count: int
    attributed_marks: float


class RepeatedQuestionGroup(BaseModel):
    fingerprint: str
    representative_text: str
    occurrence_count: int
    paper_ids: List[int]
    exam_years: List[Optional[int]]


class PYQAnalyticsResponse(BaseModel):
    subject_id: int
    confirmed_papers_count: int
    unconfirmed_papers_count: int
    confirmed_questions_count: int
    compulsory_questions_count: int
    optional_questions_count: int
    out_of_syllabus_count: int
    unmapped_count: int
    total_offered_marks_known: float
    total_attainable_marks_known: float
    unknown_marks_questions_count: int
    question_type_distribution: Dict[str, int] = {}
    marks_distribution: Dict[str, int] = {}
    year_question_counts: Dict[str, int] = {}
    topic_frequencies: List[TopicFrequencyItem] = []
    unit_frequencies: List[UnitFrequencyItem] = []
    repeated_questions: List[RepeatedQuestionGroup] = []
    non_pyq_resources_count: int = 0
    non_pyq_questions_count: int = 0
    non_pyq_numerical_count: int = 0
    non_pyq_by_type: Dict[str, int] = {}
    non_pyq_unit_coverage: Dict[str, int] = {}
    methodology_note: str = (
        "Historical paper frequency reflects confirmed past papers only and is NOT a probability prediction for future examinations."
    )


class PYQQuestionBankResponse(BaseModel):
    items: List[PYQQuestionRead]
    total: int
    limit: int
    offset: int
    has_more: bool


class PYQRecommendationItem(BaseModel):
    topic_id: int
    topic_title: str
    unit_title: str
    historical_paper_count: int
    total_confirmed_papers: int
    historical_frequency_pct: float
    student_assessment_score: Optional[float] = None
    student_has_assessments: bool
    category: str
    reason: str
    recommended_action: str


# Compact AI extraction schemas (non-union to avoid constrained-decoding limits)
class AIExtractedQuestionItem(BaseModel):
    question_number: str
    parent_question_number: Optional[str] = None
    original_text: str
    marks: Optional[float] = None
    source_page: int = 1
    question_type: str = "short_answer"
    is_compulsory: bool = True
    choice_group_label: Optional[str] = None
    has_diagram_dependency: bool = False


class AIExtractedChoiceGroupItem(BaseModel):
    group_label: str
    instruction_text: str
    rule_type: str = "all_compulsory"
    required_count: Optional[int] = None
    offered_count: Optional[int] = None
    marks_per_question: Optional[float] = None


class AIExtractedChunkOutput(BaseModel):
    choice_groups: List[AIExtractedChoiceGroupItem] = Field(default_factory=list)
    questions: List[AIExtractedQuestionItem] = Field(default_factory=list)
