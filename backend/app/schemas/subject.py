from datetime import datetime
from typing import Any, Dict, Literal, Optional, List
from pydantic import BaseModel, Field, ConfigDict


# Topic Schemas
class TopicBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    order: int = 0


class TopicCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    order: Optional[int] = None


class TopicUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    order: Optional[int] = None


class TopicRead(TopicBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    unit_id: int
    created_at: datetime


# Unit Schemas
class UnitBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    order: int = 0


class UnitCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    order: Optional[int] = None


class UnitUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    order: Optional[int] = None


class UnitRead(UnitBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    created_at: datetime


class UnitWithTopicsRead(UnitRead):
    model_config = ConfigDict(from_attributes=True)

    topics: List[TopicRead] = []


# Subject Schemas
class SubjectBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    course_code: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = None


class SubjectCreate(SubjectBase):
    pass


class SubjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    course_code: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = None


class SubjectRead(SubjectBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    created_at: datetime
    updated_at: datetime
    unit_count: int = 0
    topic_count: int = 0


class SubjectDetailRead(SubjectBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    created_at: datetime
    updated_at: datetime
    units: List[UnitWithTopicsRead] = []
    supplementary_sections: List[Dict[str, Any]] = Field(default_factory=list)


# Syllabus batch confirmation & import schemas
class SyllabusTopicInput(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    order: int = 0


class SyllabusUnitInput(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    order: int = 0
    topics: List[SyllabusTopicInput] = []


class SyllabusConfirmInput(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    course_code: Optional[str] = Field(default=None, max_length=64)
    description: Optional[str] = None
    units: List[SyllabusUnitInput] = Field(default_factory=list)
    supplementary_sections: List[Dict[str, Any]] = Field(default_factory=list)


class SubjectImportSyllabusInput(BaseModel):
    mode: Literal["merge", "replace"] = "merge"
    units: List[SyllabusUnitInput] = Field(min_length=1)
    supplementary_sections: Optional[List[Dict[str, Any]]] = None


class SubjectImportSyllabusResponse(BaseModel):
    subject: SubjectDetailRead
    added_units: int = 0
    added_topics: int = 0
    skipped_duplicates: int = 0


# Ordering & Relocation schemas
class UnitReorderInput(BaseModel):
    unit_ids: List[int] = Field(min_length=1)


class TopicReorderInput(BaseModel):
    topic_ids: List[int] = Field(min_length=1)


class TopicMoveInput(BaseModel):
    target_unit_id: int
    target_order: Optional[int] = None
