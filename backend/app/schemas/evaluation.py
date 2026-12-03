from datetime import datetime
from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field


# --- LLM Structured Output Models ---

class RubricCriterionResult(BaseModel):
    criterion: str = Field(description="The rubric criterion or key point being evaluated")
    satisfied: bool = Field(description="Whether the student adequately met or demonstrated this criterion")
    marks_awarded: float = Field(ge=0.0, description="Marks awarded for this criterion")
    evidence: str = Field(description="Evidence or justification from the student answer for this criterion")


class ShortAnswerEvaluationOutput(BaseModel):
    awarded_marks: float = Field(ge=0.0, description="Total marks awarded for this question (0 <= marks <= max_marks)")
    correctness: str = Field(description="Overall correctness: 'correct', 'partial', or 'incorrect'")
    coverage: str = Field(description="Concept coverage: 'full', 'partial', 'minimal', or 'none'")
    feedback: str = Field(description="Constructive explanation of what was done well and what was missed")
    missing_points: List[str] = Field(default_factory=list, description="Key points or concepts that were missing or incorrect")
    confidence: float = Field(ge=0.0, le=1.0, default=1.0, description="Evaluator confidence between 0.0 and 1.0")


class LongAnswerEvaluationOutput(BaseModel):
    awarded_marks: float = Field(ge=0.0, description="Total marks awarded (must equal the sum of rubric_results marks)")
    rubric_results: List[RubricCriterionResult] = Field(default_factory=list, description="Evaluation for each rubric criterion")
    feedback: str = Field(description="Constructive and comprehensive feedback on the response")
    missing_points: List[str] = Field(default_factory=list, description="Important missing points, conceptual errors, or gaps in reasoning")
    confidence: float = Field(ge=0.0, le=1.0, default=1.0, description="Evaluator confidence between 0.0 and 1.0")


# --- API Read Models ---

class QuestionEvaluationItem(BaseModel):
    id: Optional[int] = None
    attempt_id: int
    question_id: int
    awarded_marks: float
    max_marks: int
    outcome: str  # correct, partial, incorrect, unanswered
    evaluator_type: str  # deterministic_mcq, deterministic_numerical, ai_semantic_short, ai_semantic_long, unanswered
    student_answer: Optional[str] = None
    feedback: Optional[str] = None
    missing_points: List[str] = Field(default_factory=list)
    rubric_breakdown: List[RubricCriterionResult] = Field(default_factory=list)

    # Disclosed question metadata for results review
    question_text: str
    question_type: str
    options: Optional[List[str]] = None
    correct_answer: Optional[str] = None
    reference_answer: Optional[str] = None
    solution_steps: Optional[List[str]] = None
    explanation: Optional[str] = None
    unit: Optional[str] = None


class EvaluationResultRead(BaseModel):
    id: Optional[int] = None
    attempt_id: int
    test_id: int
    test_title: str
    submission_status: str
    evaluation_status: str  # not_evaluated, evaluating, completed, failed
    submitted_at: Optional[datetime] = None
    evaluated_at: Optional[datetime] = None
    total_marks: int
    obtained_marks: float
    percentage: float
    total_questions: int
    answered_questions: int
    question_evaluations: List[QuestionEvaluationItem] = Field(default_factory=list)
    error_message: Optional[str] = None
    mistakes_synced: bool = Field(default=True, description="Whether mistake records have been successfully synchronized to the mistake bank")
    provenance: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None


class EvaluationStatusResponse(BaseModel):
    attempt_id: int
    evaluation_status: str
    error_message: Optional[str] = None
