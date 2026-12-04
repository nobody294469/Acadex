from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class StudyMaterialRead(BaseModel):
    id: int
    subject_id: int
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    title: str
    original_filename: str
    resource_type: str
    mime_type: str
    file_ext: str
    file_size_bytes: int
    content_hash: str
    processing_status: str
    extraction_version: str
    page_or_slide_count: int
    passage_count: int
    non_text_count: int
    warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class StudyMaterialPassageRead(BaseModel):
    id: int
    material_id: int
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    passage_index: int
    locator_type: str
    locator_number: Optional[int] = None
    locator_label: str
    heading: Optional[str] = None
    content: str
    speaker_notes: Optional[str] = None
    has_non_text_content: bool
    non_text_note: Optional[str] = None
    char_count: int
    estimated_tokens: int


class StudyMaterialUpdateRequest(BaseModel):
    title: Optional[str] = None
    resource_type: Optional[str] = None
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    clear_unit: bool = False
    clear_topic: bool = False


class StudyMaterialBatchUploadError(BaseModel):
    filename: str
    detail: str


class StudyMaterialBatchUploadResponse(BaseModel):
    uploaded: List[StudyMaterialRead] = Field(default_factory=list)
    errors: List[StudyMaterialBatchUploadError] = Field(default_factory=list)


class StudyMaterialSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    material_ids: Optional[List[int]] = None
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    strict_unit_filter: bool = False
    limit: int = Field(default=8, ge=1, le=25)
    max_context_tokens: int = Field(default=4000, ge=250, le=12000)


class StudyMaterialSearchHit(BaseModel):
    citation_id: str
    passage_id: int
    material_id: int
    material_title: str
    original_filename: str
    resource_type: str
    unit_id: Optional[int] = None
    topic_id: Optional[int] = None
    passage_index: int
    locator_type: str
    locator_number: Optional[int] = None
    locator_label: str
    heading: Optional[str] = None
    content: str
    speaker_notes: Optional[str] = None
    has_non_text_content: bool
    non_text_note: Optional[str] = None
    estimated_tokens: int
    score: float


class StudyMaterialSearchResponse(BaseModel):
    query: str
    retrieval_engine: str
    results: List[StudyMaterialSearchHit] = Field(default_factory=list)
    total_estimated_tokens: int
    sufficient_evidence: bool
    insufficiency_reason: Optional[str] = None
