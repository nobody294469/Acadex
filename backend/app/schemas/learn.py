from datetime import datetime
from typing import Any, Dict, Optional, List, Literal
from pydantic import BaseModel, Field, ConfigDict

ExplanationMode = Literal[
    "simple",
    "detailed",
    "custom",
    "eli5",
    "analogy",
    "examples",
    "key_points"
]


class ExplanationSection(BaseModel):
    heading: str
    content: str


class ExplanationExample(BaseModel):
    type: Literal["conceptual", "worked"]
    title: str
    description: str


class TopicExplanationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    mode: str
    overview: str
    sections: List[ExplanationSection] = Field(default_factory=list)
    examples: List[ExplanationExample] = Field(default_factory=list)
    key_points: List[str] = Field(default_factory=list)
    approach_used: str = Field(
        default="Direct standard explanation",
        description="Explains the pedagogical approach used, notably when 'explain differently' is invoked"
    )


class TopicExplanationRequest(BaseModel):
    mode: ExplanationMode = "simple"
    differently: bool = False  # Set to true for "Explain Differently"
    custom_instruction: Optional[str] = None  # Specific quick action or user-provided prompt
    grounding_mode: Literal["syllabus_only", "selected_sources", "syllabus_plus_selected_sources"] = "syllabus_only"
    selected_material_ids: Optional[List[int]] = None


class FollowUpRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class FollowUpResponse(BaseModel):
    answer: str
    relevant_concepts: List[str] = Field(default_factory=list)


class LearningMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    created_at: datetime


class UnderstandingCheckItem(BaseModel):
    question: str
    options: List[str] = Field(min_length=2)
    correct_answer: str
    feedback: str


class UnderstandingCheckGenerationResponse(BaseModel):
    questions: List[UnderstandingCheckItem] = Field(default_factory=list)


class UnderstandingCheckQuestionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    options: List[str] = Field(default_factory=list)
    answered: bool = False
    student_answer: Optional[str] = None
    is_correct: Optional[bool] = None
    feedback: Optional[str] = None
    correct_answer: Optional[str] = None


class UnderstandingCheckAnswerRequest(BaseModel):
    selected_answer: str = Field(min_length=1)


class LearningSessionDetailRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    session_id: int
    topic_id: int
    topic_title: str
    unit_title: str
    subject_name: str
    mode: str
    explanation: Optional[TopicExplanationResponse] = None
    messages: List[LearningMessageRead] = Field(default_factory=list)
    checks: List[UnderstandingCheckQuestionRead] = Field(default_factory=list)
    provenance: Optional[str] = "unknown"
    provider: Optional[str] = None
    model: Optional[str] = None
    grounding_mode: str = "syllabus_only"
    selected_material_ids: List[int] = Field(default_factory=list)
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    grounding_warnings: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
