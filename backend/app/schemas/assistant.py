from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class AssistantStructuredReply(BaseModel):
    answer_markdown: str = Field(description="Clear, well-structured Markdown/LaTeX academic explanation with inline [S...-P...] citations where supported.")
    citations_used: List[str] = Field(default_factory=list, description="Exact citation_ids from supplied excerpts that support this answer.")
    supplementary_notes: Optional[str] = Field(default=None, description="Optional brief note on any supplementary AI explanation or source conflict/correction.")
    suggested_follow_ups: List[str] = Field(default_factory=list, description="2-3 concise, context-relevant next questions.")


class AssistantConversationCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    grounding_mode: Literal["syllabus_only", "selected_sources", "syllabus_plus_selected_sources"] = "syllabus_plus_selected_sources"
    selected_material_ids: Optional[List[int]] = None


class AssistantConversationUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    clear_unit: bool = False
    clear_topic: bool = False
    grounding_mode: Optional[Literal["syllabus_only", "selected_sources", "syllabus_plus_selected_sources"]] = None
    selected_material_ids: Optional[List[int]] = None


class AssistantAskRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    grounding_mode: Optional[Literal["syllabus_only", "selected_sources", "syllabus_plus_selected_sources"]] = None
    selected_material_ids: Optional[List[int]] = None
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    target_material_id: Optional[int] = None
    target_locator_number: Optional[int] = None  # Explicit page or slide number
    include_visual_analysis: bool = False


class AssistantMessageRead(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    grounding_mode: str
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_warnings: List[str] = Field(default_factory=list)
    follow_up_suggestions: List[str] = Field(default_factory=list)
    visual_analysis_used: bool = False
    visual_locator_label: Optional[str] = None
    provenance: str = "unknown"
    provider: Optional[str] = None
    model: Optional[str] = None
    status: str = "completed"
    error_message: Optional[str] = None
    created_at: datetime


class AssistantConversationRead(BaseModel):
    id: int
    subject_id: int
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    title: str
    grounding_mode: str
    selected_material_ids: List[int] = Field(default_factory=list)
    message_count: int
    created_at: datetime
    updated_at: datetime


class AssistantConversationDetailRead(AssistantConversationRead):
    messages: List[AssistantMessageRead] = Field(default_factory=list)
