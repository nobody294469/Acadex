from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict


class TopicExtraction(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str = Field(min_length=1, max_length=255)
    order: int = 0
    description: Optional[str] = None
    subtopics: List[str] = Field(default_factory=list)
    source_page: Optional[int] = None
    source_excerpt: Optional[str] = None
    uncertain: bool = False


class UnitExtraction(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str = Field(min_length=1, max_length=255)
    order: int = 0
    teaching_hours: Optional[str] = None
    source_page: Optional[int] = None
    uncertain: bool = False
    topics: List[TopicExtraction] = Field(default_factory=list)


class SupplementarySection(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    section_type: str  # practicals | objectives | outcomes | references | exam_scheme | tutorials | other
    title: str
    items: List[str] = Field(default_factory=list)
    source_page: Optional[int] = None


class DetectedSubjectSection(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    subject_name: str
    course_code: Optional[str] = None
    start_page: Optional[int] = None
    end_page: Optional[int] = None
    excerpt: str = ""
    raw_text: str = ""


class SyllabusExtractionResult(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    subject_name: Optional[str] = None
    course_code: Optional[str] = None
    description: Optional[str] = None
    teaching_hours: Optional[str] = None
    units: List[UnitExtraction] = Field(default_factory=list)
    supplementary_sections: List[SupplementarySection] = Field(default_factory=list)
    detected_subjects: List[DetectedSubjectSection] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    is_mock: bool = False


class SyllabusTextExtractRequest(BaseModel):
    text: str = Field(min_length=10, description="Raw syllabus text to extract")
    subject_name: Optional[str] = None
    page_range: Optional[str] = None
