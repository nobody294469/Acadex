"""Type definitions and contracts for the Cloud-First Multi-Provider AI Architecture.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Any, Dict, List, Tuple
from pydantic import BaseModel, Field


class AIProviderID(str, Enum):
    GEMINI = "gemini"
    GROQ = "groq"
    OPENROUTER = "openrouter"
    CLOUDFLARE = "cloudflare"
    # Reserved extension points (not activated in Phase 12B.1):
    # SAMBANOVA = "sambanova"
    # NVIDIA = "nvidia"
    MOCK = "mock"


class PrivacyClassification(str, Enum):
    SYNTHETIC_EVALUATION = "synthetic_evaluation"
    GENERAL_PUBLIC_ACADEMIC = "general_public_academic"
    USER_PROVIDED_ACADEMIC = "user_provided_academic"
    PRIVATE_RESTRICTED = "private_restricted"


class AIMode(str, Enum):
    MOCK = "mock"
    RESTRICTED_DEV_LIVE = "restricted_dev_live"
    LIVE = "live"
    UNAVAILABLE = "unavailable"


class AuthorizationEnvironment(str, Enum):
    MOCK = "mock"
    RESTRICTED_DEV = "restricted_dev"
    PRODUCTION = "production"


class AcademicDomain(str, Enum):
    GENERAL = "general"
    MATHEMATICS = "mathematics"
    ALGORITHMS = "algorithms"
    COMPUTER_SCIENCE = "computer_science"
    DATABASE_SYSTEMS = "database_systems"
    OPERATING_SYSTEMS = "operating_systems"
    COMPUTER_NETWORKS = "computer_networks"
    CMOS_CIRCUITS = "cmos_circuits"
    DIGITAL_ELECTRONICS = "digital_electronics"
    EMBEDDED_SYSTEMS = "embedded_systems"
    AUTOMATA_THEORY = "automata_theory"
    UNKNOWN = "unknown"


class TaskEvidenceStatus(str, Enum):
    EVALUATED_PASSED = "evaluated_passed"
    PROVISIONAL_DEV_AUTHORIZED = "provisional_dev_authorized"
    UNEVALUATED = "unevaluated"
    DOMAIN_RESTRICTED = "domain_restricted"
    PENDING_MANUAL_REVIEW = "pending_manual_review"
    FAILED_EVALUATION = "failed_evaluation"
    FULLY_QUALIFIED = "fully_qualified"


class ModelQualificationStatus(str, Enum):
    LEGACY_DEVELOPMENT_AUTHORIZED = "legacy_development_authorized"
    NOT_EVALUATED = "not_evaluated"
    EVALUATION_PENDING = "evaluation_pending"
    TASK_QUALIFIED = "task_qualified"
    QUALIFIED = "task_qualified"  # Backward-compatible alias
    RESTRICTED = "restricted"
    CONDITIONAL = "restricted"  # Alias for restricted/conditional qualification
    FAILED_EVALUATION = "failed_evaluation"
    DISQUALIFIED = "failed_evaluation"  # Alias for failed evaluation
    DISABLED = "disabled"
    MOCK_ONLY = "mock_only"


class EducationalRiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EducationalTaskCategory(str, Enum):
    SYLLABUS_EXTRACTION = "syllabus_extraction"
    SIMPLE_EXPLANATION = "simple_explanation"
    DETAILED_EXPLANATION = "detailed_explanation"
    ALTERNATIVE_EXPLANATION = "alternative_explanation"
    FOLLOW_UP_LEARNING = "follow_up_learning"
    NOTES_GENERATION = "notes_generation"
    UNDERSTANDING_CHECK_GENERATION = "understanding_check_generation"
    QUESTION_GENERATION = "question_generation"
    QUESTION_VALIDATION = "question_validation"
    NUMERICAL_QUESTION_GENERATION = "numerical_question_generation"
    SUBJECTIVE_ANSWER_EVALUATION = "subjective_answer_evaluation"
    TARGETED_REVISION = "targeted_revision"
    # Reserved for future phases
    VISUAL_REVISION_GENERATION = "visual_revision_generation"  # Phase 8
    PYQ_ANALYSIS = "pyq_analysis"                              # Phase 9
    PYQ_EXTRACTION = "pyq_extraction"                          # Phase 9
    PYQ_MAPPING = "pyq_mapping"                                # Phase 9
    PYQ_ANSWER_GENERATION = "pyq_answer_generation"            # Phase 9


class TaskDomainEvidence(BaseModel):
    task: EducationalTaskCategory
    status: TaskEvidenceStatus
    evidence_summary: str
    dev_authorized: bool = False
    prod_qualified: bool = False
    restricted_domains: List[str] = Field(default_factory=list)


class AIUsageMetadata(BaseModel):
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    reasoning_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[float] = None
    compute_units: Optional[float] = None
    compute_unit_name: Optional[str] = None
    raw_usage: Optional[Dict[str, Any]] = None


class AIResponseMetadata(BaseModel):
    provider_id: str = "mock"
    model_id: str = "mock-academic-engine"
    execution_mode: str = "mock"
    correlation_id: str = "default-correlation-id"
    usage: AIUsageMetadata = Field(default_factory=AIUsageMetadata)
    structured_validation_passed: bool = True
    latency_ms: float = 0.0
    retries: int = 0
    provenance: str = "ai_live"  # "ai_live", "mock", or "unknown"

    # Cache delivery tracking (preserves original provider/model/provenance)
    is_cached: bool = False
    cached_at: Optional[datetime] = None
    original_provider_id: Optional[str] = None
    original_model_id: Optional[str] = None
    original_created_at: Optional[datetime] = None
    uncertain_execution: bool = False

    # Phase 7.2D: Domain, validation, and multi-provider provenance
    academic_domain: Optional[str] = None
    validation_status: str = "not_applicable"  # verified, pending_review, failed, not_applicable
    contributing_providers: List[str] = Field(default_factory=list)
    routing_diagnostics: Dict[str, Any] = Field(default_factory=dict)

    @property
    def provider(self) -> str:
        return self.provider_id

    @property
    def model(self) -> str:
        return self.model_id


class ProviderCapability(BaseModel):
    supports_structured_json: bool = True
    supports_native_json_schema: bool = True
    supports_streaming: bool = False
    supports_system_prompt: bool = True
    max_context_window: Optional[int] = None
    max_output_tokens: Optional[int] = None


class ModelInfo(BaseModel):
    model_id: str
    provider_id: str
    api_model_name: str
    display_name: str
    enabled: bool = False
    context_window: Optional[int] = None
    max_output_tokens: Optional[int] = None
    supports_structured_json: bool = True
    supports_native_json_schema: bool = False
    supports_reasoning: bool = False
    supports_multimodal: bool = False
    supports_vision: bool = False

    # Granular availability, pricing, and qualification separation (Phase 7.2C / 12B.1)
    published_availability: bool = True
    published_free_tier: bool = True
    requires_paid_plan: bool = False
    published_paid_pricing: Optional[str] = None
    account_specific_availability: Optional[bool] = None  # None = unknown until account inspected
    account_eligibility_verified: bool = False  # Confirmed free usage entitlement on account
    is_deprecated: bool = False
    deprecation_notes: Optional[str] = None

    # Privacy & compute-unit metadata (Phase 12B.1)
    privacy_retention_policy: str = "unknown"  # zero_data_retention, standard_retention, unknown
    privacy_training_policy: str = "unknown"   # no_training, opt_in_or_review, unknown
    allowed_privacy_classes: List[PrivacyClassification] = Field(
        default_factory=lambda: [
            PrivacyClassification.SYNTHETIC_EVALUATION,
            PrivacyClassification.GENERAL_PUBLIC_ACADEMIC,
        ]
    )
    neurons_per_1k_input_tokens: Optional[float] = None
    neurons_per_1k_output_tokens: Optional[float] = None

    doc_reference: str = ""
    metadata_verification_date: str = "2026-11-28"
    qualification_status: ModelQualificationStatus = ModelQualificationStatus.NOT_EVALUATED
    allowed_task_categories: List[EducationalTaskCategory] = Field(default_factory=list)

    # Phase 7.2D: Evidence-based routing, latency, and domain restrictions
    is_slow_async_only: bool = False
    avg_latency_ms: Optional[float] = None
    max_observed_latency_ms: Optional[float] = None
    restricted_domains: List[str] = Field(default_factory=list)
    allowed_domains: List[str] = Field(default_factory=list)  # If non-empty, only these domains are permitted
    provisional_dev_tasks: List[EducationalTaskCategory] = Field(default_factory=list)
    task_evidence: Dict[str, TaskDomainEvidence] = Field(default_factory=dict)


class TaskRequirements(BaseModel):
    task_category: EducationalTaskCategory
    description: str
    risk_level: EducationalRiskLevel
    requires_structured_output: bool = True
    default_max_output_tokens: int = 4096
    temperature: float = 0.2
    recommended_model_tier: str = "fast_reliable"


class AIOperationContext(BaseModel):
    operation_id: str
    student_id: Optional[int] = None
    subject_id: Optional[int] = None
    task: EducationalTaskCategory
    risk_level: EducationalRiskLevel = EducationalRiskLevel.MEDIUM
    output_token_budget: int = 4096
    max_retries: int = 2
    idempotency_key: Optional[str] = None
    prompt_version: str = "v1"

    # Composite operation budgets and execution limits
    call_budget: int = 5
    calls_made: int = 0
    remaining_token_budget: Optional[int] = None
    deadline: Optional[datetime] = None
    remaining_retries: Optional[int] = None
    max_calls: Optional[int] = None
    max_tokens: Optional[int] = None
    tokens_consumed: int = 0

    # Targeted execution and comparative benchmarking isolation
    execution_mode: Optional[str] = None
    preferred_provider: Optional[str] = None
    preferred_model: Optional[str] = None
    bypass_qualification_check: bool = False

    # Phase 7.2D: Domain-aware routing & execution strategy
    academic_domain: AcademicDomain = AcademicDomain.UNKNOWN
    subject_name: Optional[str] = None
    unit_title: Optional[str] = None
    topic_title: Optional[str] = None
    complexity_level: str = "medium"
    is_interactive: bool = True
    max_latency_ms: Optional[int] = None
    allow_provisional_dev: bool = False
    required_capabilities: List[str] = Field(default_factory=list)
    required_context_tokens: Optional[int] = None
    exclude_models: List[str] = Field(default_factory=list)

    # Phase 12B.1: Privacy & source-material routing context
    privacy_classification: PrivacyClassification = PrivacyClassification.GENERAL_PUBLIC_ACADEMIC
    contains_private_source_material: bool = False
    source_consent_granted: bool = False

    def model_post_init(self, __context: Any) -> None:
        if self.max_calls is not None:
            self.call_budget = self.max_calls
        if self.max_tokens is not None:
            self.remaining_token_budget = self.max_tokens
        if self.remaining_token_budget is None:
            self.remaining_token_budget = self.output_token_budget
        if self.remaining_retries is None:
            self.remaining_retries = self.max_retries

    def can_call(self) -> Tuple[bool, str]:
        """Validates whether composite operation budget allows another provider invocation."""
        if self.deadline and datetime.now(timezone.utc) > self.deadline:
            return False, f"Composite operation overall deadline exceeded for op '{self.operation_id}'."
        if self.calls_made >= self.call_budget:
            return False, f"Composite call budget exhausted ({self.calls_made}/{self.call_budget}) for op '{self.operation_id}'."
        if self.remaining_retries is not None and self.remaining_retries < 0:
            return False, f"Composite retry budget exhausted for op '{self.operation_id}'."
        if self.remaining_token_budget is not None and self.remaining_token_budget <= 0:
            return False, f"Composite token budget exhausted for op '{self.operation_id}'."
        return True, ""

    def record_call_consumption(self, tokens_used: int) -> None:
        """Decrements remaining token budget and increments calls made."""
        self.calls_made += 1
        if self.remaining_retries is not None:
            self.remaining_retries -= 1
        if self.remaining_token_budget is not None:
            self.remaining_token_budget = max(0, self.remaining_token_budget - tokens_used)


class ProviderHealthStatus(str, Enum):
    AVAILABLE = "available"
    TEMPORARILY_RATE_LIMITED = "temporarily_rate_limited"
    DAILY_QUOTA_EXHAUSTED = "daily_quota_exhausted"
    COOLING_DOWN = "cooling_down"
    UNAVAILABLE = "unavailable"
    MISCONFIGURED = "misconfigured"
    INVALID_CREDENTIALS = "invalid_credentials"
    DISABLED = "disabled"
    UNKNOWN = "unknown"

