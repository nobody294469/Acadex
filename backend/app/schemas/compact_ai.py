"""Compact AI-facing structured output schemas.

These schemas keep the AI focused purely on essential academic content while
eliminating presentation boilerplate, layout hints, IDs, and union-type
(`anyOf`) bloat so providers like Groq can use native `strict: true`
`json_schema` mode within tight ITPM/TPM budgets.

All outputs are deterministically assembled into canonical schemas
(`TopicExplanationResponse`, `StructuredNoteContent`, `VisualRevisionContent`)
by `app.services.compact_assembly`.
"""

from typing import List, Literal
from pydantic import BaseModel, Field


class CompactSectionAI(BaseModel):
    heading: str
    content: str


class CompactExampleAI(BaseModel):
    type: Literal["conceptual", "worked"]
    title: str
    description: str


class CompactExplanationAI(BaseModel):
    overview: str
    sections: List[CompactSectionAI] = Field(..., min_length=1, max_length=6)
    examples: List[CompactExampleAI] = Field(..., min_length=1, max_length=3)
    key_points: List[str] = Field(..., min_length=2, max_length=6)


class CompactNoteSectionAI(BaseModel):
    heading: str
    content: str


class CompactNoteDefinitionAI(BaseModel):
    term: str
    definition: str


class CompactNoteFormulaAI(BaseModel):
    name: str
    formula: str
    variables: List[str] = Field(..., max_length=6)
    conditions: str


class CompactNoteQAAI(BaseModel):
    question: str
    answer: str
    marks: Literal["1", "2", "3", "4", "5", "8", "10", "Short", "Long"]


class CompactNoteAI(BaseModel):
    summary: str
    sections: List[CompactNoteSectionAI] = Field(..., min_length=1, max_length=6)
    definitions: List[CompactNoteDefinitionAI] = Field(..., max_length=6)
    formulas: List[CompactNoteFormulaAI] = Field(..., max_length=6)
    qa_pairs: List[CompactNoteQAAI] = Field(..., max_length=5)
    key_takeaways: List[str] = Field(..., min_length=2, max_length=6)


class CompactVisualDefAI(BaseModel):
    term: str
    definition: str


class CompactVisualFormulaAI(BaseModel):
    title: str
    expression: str
    conditions: str
    example: str


class CompactVisualExampleAI(BaseModel):
    title: str
    problem: str
    steps: List[str] = Field(..., min_length=1, max_length=6)
    final_answer: str


class CompactVisualRevisionAI(BaseModel):
    learning_objective: str
    definitions: List[CompactVisualDefAI] = Field(..., max_length=5)
    formulas: List[CompactVisualFormulaAI] = Field(..., max_length=4)
    worked_examples: List[CompactVisualExampleAI] = Field(..., max_length=2)
    exam_tips: List[str] = Field(..., min_length=1, max_length=5)
    verified_primitives: List[str] = Field(..., max_length=2)
