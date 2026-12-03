"""Core data structures and schemas for Educational AI Benchmarking.
"""

from typing import Dict, List, Optional, Any, Union
from enum import Enum
from datetime import datetime, timezone
from pydantic import BaseModel, Field

from app.services.ai.types import EducationalTaskCategory, ModelQualificationStatus


class BenchmarkCaseType(str, Enum):
    STANDARD = "standard"
    NUMERICAL = "numerical"
    ADVERSARIAL_FLAWED_MCQ = "adversarial_flawed_mcq"
    ADVERSARIAL_AMBIGUOUS = "adversarial_ambiguous"
    ADVERSARIAL_OUT_OF_SYLLABUS = "adversarial_out_of_syllabus"
    ADVERSARIAL_FORMULA_ERROR = "adversarial_formula_error"
    ADVERSARIAL_PROMPT_INJECTION = "adversarial_prompt_injection"


class GroundTruth(BaseModel):
    expected_answer: Optional[str] = None
    numerical_value: Optional[float] = None
    numerical_tolerance: Optional[float] = 0.01  # 1% default relative tolerance
    units: Optional[str] = None
    required_keywords: List[str] = Field(default_factory=list)
    forbidden_terms: List[str] = Field(default_factory=list)
    intermediate_reasoning_steps: List[str] = Field(default_factory=list)
    required_assumptions: List[str] = Field(default_factory=list)
    acceptable_alternatives: List[str] = Field(default_factory=list)
    reference_rubric: Optional[Dict[str, float]] = None
    manual_review_status: str = Field(default="verified")  # verified, pending_manual_review
    is_valid_question: Optional[bool] = None
    expected_failure_gate: Optional[str] = None


class BenchmarkCase(BaseModel):
    case_id: str = Field(description="Unique identifier e.g. MATH-NUM-001")
    subject: str = Field(description="Subject: Engineering Mathematics, DAA, Digital Electronics, Embedded Systems, OS, Computer Networks")
    topic: str = Field(description="Curriculum topic e.g. Master Theorem, Eigenvalues")
    task_category: EducationalTaskCategory = Field(description="Target educational task")
    case_type: BenchmarkCaseType = Field(default=BenchmarkCaseType.STANDARD)
    difficulty: str = Field(default="medium", description="easy, medium, hard")
    system_prompt: str
    user_prompt: str
    response_schema_name: Optional[str] = None
    ground_truth: GroundTruth
    description: str
    version: int = Field(default=1, description="Case content revision number")
    content_fingerprint: str = Field(default="", description="Deterministic SHA256 content fingerprint")
    revision_date: str = Field(default="2026-11-28", description="Date of last prompt or ground truth modification")

    def model_post_init(self, __context: Any) -> None:
        if not self.content_fingerprint:
            import hashlib
            raw_content = (
                f"{self.subject}|{self.topic}|{self.task_category.value}|{self.case_type.value}|"
                f"{self.system_prompt}|{self.user_prompt}|{self.ground_truth.model_dump_json()}"
            )
            self.content_fingerprint = hashlib.sha256(raw_content.encode("utf-8")).hexdigest()[:16]


class CaseEvaluationScore(BaseModel):
    case_id: str
    passed: bool
    score_percentage: float = 0.0
    critical_gate_failed: bool = False
    critical_gate_reason: Optional[str] = None
    manual_review_required: bool = False
    confidence_assessment: str = "automated_deterministic"
    metrics_breakdown: Dict[str, float] = Field(default_factory=dict)
    details: Dict[str, Any] = Field(default_factory=dict)


class TaskBenchmarkSummary(BaseModel):
    task_category: str
    total_cases: int
    passed_cases: int
    pass_rate_percentage: float
    average_score_percentage: float
    critical_failures_count: int
    qualification_met: bool


class ModelBenchmarkReport(BaseModel):
    benchmark_id: str
    provider_id: str
    model_id: str
    execution_mode: str  # offline, live, dry_run
    dataset_version: str = "v1.0"
    prompt_version: str = "v1.0"
    rubric_version: str = "v1.0"
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    total_cases_evaluated: int = 0
    passed_cases_count: int = 0
    overall_score_percentage: float = 0.0
    overall_qualification_status: ModelQualificationStatus = ModelQualificationStatus.NOT_EVALUATED
    critical_failures_count: int = 0
    task_summaries: Dict[str, TaskBenchmarkSummary] = Field(default_factory=dict)
    subject_scores: Dict[str, float] = Field(default_factory=dict)
    case_results: List[CaseEvaluationScore] = Field(default_factory=list)
    total_tokens_consumed: int = 0
    total_latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    recommendations: List[str] = Field(default_factory=list)
