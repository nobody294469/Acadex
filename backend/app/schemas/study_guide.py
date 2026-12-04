from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


class GenerationScopeInput(BaseModel):
    scope_type: Literal["single_topic", "multi_topic", "unit", "subject"]
    unit_id: Optional[int] = None
    topic_ids: List[int] = Field(default_factory=list)
    exclude_supplementary: bool = True


class StudyGuideCreateRequest(BaseModel):
    subject_id: int
    material_type: Literal["learn_guide", "notes_guide"] = "learn_guide"
    scope: GenerationScopeInput
    study_purpose: Literal[
        "learn_from_scratch",
        "exam_prep",
        "quick_revision",
        "problem_solving",
        "custom",
    ] = "learn_from_scratch"
    format_or_mode: str = "detailed"
    detail_level: Literal["concise", "standard", "comprehensive"] = "standard"
    study_time_minutes: Optional[int] = Field(default=None, ge=5, le=600)
    custom_instruction: Optional[str] = Field(default=None, max_length=1000)
    reuse_strategy: Literal["reuse_compatible", "generate_missing", "regenerate_all"] = "reuse_compatible"
    title: Optional[str] = Field(default=None, max_length=255)
    grounding_mode: Literal["syllabus_only", "selected_sources", "syllabus_plus_selected_sources"] = "syllabus_only"
    selected_material_ids: Optional[List[int]] = None
    # Deterministic offline test controls (only honored in mock mode)
    simulate_quota_after_sections: Optional[int] = Field(default=None, ge=0, le=50)
    simulate_fail_section_order: Optional[int] = Field(default=None, ge=1, le=50)


class TopicContentBlock(BaseModel):
    topic_id: int
    topic_title: str
    explanation: str
    definitions: List[str] = Field(default_factory=list)
    formulas: List[str] = Field(default_factory=list)
    examples: List[str] = Field(default_factory=list)
    common_mistakes: List[str] = Field(default_factory=list)
    key_points: List[str] = Field(default_factory=list)


class ComparisonTable(BaseModel):
    headers: List[str] = Field(default_factory=list)
    rows: List[List[str]] = Field(default_factory=list)


class StudyGuideSectionContent(BaseModel):
    section_title: str
    overview: str
    topic_blocks: List[TopicContentBlock] = Field(default_factory=list)
    comparison_table: Optional[ComparisonTable] = None
    exam_guidance: Optional[str] = None


class PlannedSectionInfo(BaseModel):
    section_order: int
    unit_id: int
    unit_title: str
    title: str
    topic_ids: List[int]
    topic_titles: List[str]
    action: Literal["reuse", "generate"]
    compatible_source_type: Optional[str] = None
    compatible_source_id: Optional[int] = None


class GenerationPreviewResponse(BaseModel):
    subject_id: int
    subject_name: str
    scope_type: str
    scope_summary: str
    units_count: int
    topics_count: int
    material_type: str
    study_purpose: str
    format_or_mode: str
    detail_level: str
    time_adaptation_note: str
    reusable_sections_count: int
    new_generation_sections_count: int
    planned_sections: List[PlannedSectionInfo] = Field(default_factory=list)
    estimated_calls: int
    estimated_tokens: int
    may_pause_for_quota: bool
    usage_allowance_summary: str
    warnings: List[str] = Field(default_factory=list)


class StudyGuideSectionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    guide_id: int
    unit_id: Optional[int] = None
    unit_title: str
    section_order: int
    title: str
    topic_ids: List[int] = Field(default_factory=list)
    topic_titles: List[str] = Field(default_factory=list)
    status: str
    content: Optional[StudyGuideSectionContent] = None
    source_note_id: Optional[int] = None
    source_learning_session_id: Optional[int] = None
    is_edited: bool
    provenance: str
    provider: Optional[str] = None
    model: Optional[str] = None
    grounding_mode: str = "syllabus_only"
    selected_material_ids: List[int] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class GenerationJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    guide_id: int
    status: str
    call_budget: int
    calls_used: int
    token_budget: int
    tokens_used: int
    reused_sections: int
    completed_sections: int
    total_sections: int
    cancel_requested: bool
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class StudyGuideSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    material_type: str
    title: str
    scope_type: str
    study_purpose: str
    format_or_mode: str
    detail_level: str
    study_time_minutes: Optional[int] = None
    status: str
    total_sections: int
    completed_sections: int
    is_edited: bool
    provenance: str
    provider: Optional[str] = None
    model: Optional[str] = None
    grounding_mode: str = "syllabus_only"
    selected_material_ids: List[int] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_warnings: List[str] = Field(default_factory=list)
    unit_ids: List[int] = Field(default_factory=list)
    topic_ids: List[int] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class StudyGuideDetailRead(StudyGuideSummaryRead):
    scope_snapshot: Dict[str, Any] = Field(default_factory=dict)
    custom_instruction: Optional[str] = None
    sections: List[StudyGuideSectionRead] = Field(default_factory=list)
    latest_job: Optional[GenerationJobRead] = None


class StudyGuideSectionUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    content: StudyGuideSectionContent


class StudyGuideFollowUpRequest(BaseModel):
    section_id: Optional[int] = None
    topic_id: Optional[int] = None
    question: str = Field(min_length=2, max_length=1000)
    action_type: Literal[
        "follow_up",
        "explain_differently",
        "another_example",
        "calculation_step",
        "formula_breakdown",
        "exam_answer",
    ] = "follow_up"


class StudyGuideMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    guide_id: int
    section_id: Optional[int] = None
    topic_id: Optional[int] = None
    role: str
    action_type: Optional[str] = None
    content: str
    provenance: str
    provider: Optional[str] = None
    model: Optional[str] = None
    grounding_mode: str = "syllabus_only"
    selected_material_ids: List[int] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_warnings: List[str] = Field(default_factory=list)
    created_at: datetime
