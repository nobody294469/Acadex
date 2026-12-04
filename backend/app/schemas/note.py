from datetime import datetime
from typing import Any, Dict, Optional, List, Literal
from pydantic import BaseModel, Field, ConfigDict

NoteType = Literal[
    "detailed",
    "short",
    "exam_oriented",
    "qa",
    "definitions",
    "formula_sheet",
    "last_minute",
    "custom",
]


class NoteSection(BaseModel):
    heading: str
    content: str  # Markdown text, structured paragraphs
    subsections: List[str] = Field(default_factory=list)


class NoteQAItem(BaseModel):
    question: str
    answer: str
    marks_weight: Optional[str] = None  # e.g., "5 Marks", "10 Marks", "Short Question"


class NoteDefinitionItem(BaseModel):
    term: str
    definition: str
    context_or_example: Optional[str] = None


class NoteFormulaItem(BaseModel):
    name: str
    formula: str  # LaTeX or mathematical notation
    variable_definitions: List[str] = Field(default_factory=list)
    units_or_notes: Optional[str] = None


class StructuredNoteContent(BaseModel):
    title: str
    subtitle: Optional[str] = None
    summary: str
    note_type: NoteType
    sections: List[NoteSection] = Field(default_factory=list)
    qa_pairs: List[NoteQAItem] = Field(default_factory=list)
    definitions: List[NoteDefinitionItem] = Field(default_factory=list)
    formulas: List[NoteFormulaItem] = Field(default_factory=list)
    key_takeaways: List[str] = Field(default_factory=list)
    custom_notes_metadata: Optional[str] = None


class NoteGenerateRequest(BaseModel):
    note_type: NoteType
    unit_id: int
    topic_id: Optional[int] = None
    custom_instruction: Optional[str] = None
    force_regenerate: bool = False
    grounding_mode: Literal["syllabus_only", "selected_sources", "syllabus_plus_selected_sources"] = "syllabus_only"
    selected_material_ids: Optional[List[int]] = None


class NoteUpdateRequest(BaseModel):
    title: Optional[str] = None
    content: StructuredNoteContent


class NoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    subject_id: int
    unit_id: int
    topic_id: Optional[int] = None
    note_type: str
    title: str
    custom_instruction: Optional[str] = None
    content: StructuredNoteContent
    is_edited: bool
    provenance: Optional[str] = "unknown"
    provider: Optional[str] = None
    model: Optional[str] = None
    grounding_mode: str = "syllabus_only"
    selected_material_ids: List[int] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_warnings: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    unit_title: Optional[str] = None
    topic_title: Optional[str] = None
    subject_name: Optional[str] = None


class NoteListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    unit_id: int
    topic_id: Optional[int] = None
    note_type: str
    title: str
    custom_instruction: Optional[str] = None
    is_edited: bool
    provenance: Optional[str] = "unknown"
    provider: Optional[str] = None
    model: Optional[str] = None
    grounding_mode: str = "syllabus_only"
    selected_material_ids: List[int] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_warnings: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    unit_title: Optional[str] = None
    topic_title: Optional[str] = None
