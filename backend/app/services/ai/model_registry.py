"""Centralized Model Registry and Capability Catalogue.

Maintains verified capability, pricing eligibility, and educational qualification metadata
for all configured AI models against official provider documentation.
"""

from typing import Dict, List, Optional, Tuple
from app.services.ai.types import (
    AIProviderID,
    AcademicDomain,
    AIOperationContext,
    AuthorizationEnvironment,
    EducationalRiskLevel,
    EducationalTaskCategory,
    ModelInfo,
    ModelQualificationStatus,
    PrivacyClassification,
    TaskDomainEvidence,
    TaskEvidenceStatus,
)

ALL_EDUCATIONAL_TASKS = [
    EducationalTaskCategory.SYLLABUS_EXTRACTION,
    EducationalTaskCategory.SIMPLE_EXPLANATION,
    EducationalTaskCategory.DETAILED_EXPLANATION,
    EducationalTaskCategory.ALTERNATIVE_EXPLANATION,
    EducationalTaskCategory.FOLLOW_UP_LEARNING,
    EducationalTaskCategory.NOTES_GENERATION,
    EducationalTaskCategory.UNDERSTANDING_CHECK_GENERATION,
    EducationalTaskCategory.QUESTION_GENERATION,
    EducationalTaskCategory.QUESTION_VALIDATION,
    EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
    EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
    EducationalTaskCategory.TARGETED_REVISION,
]

# Static Registry of Verified Models and Candidate Endpoints
_MODEL_CATALOGUE: Dict[str, ModelInfo] = {
    # --------------------------------------------------------------------------
    # Google Gemini Models (Baseline Authorized Development Providers)
    # Reference: https://ai.google.dev/gemini-api/docs/models
    # --------------------------------------------------------------------------
    "gemini-3.8-flash": ModelInfo(
        model_id="gemini-3.8-flash",
        provider_id=AIProviderID.GEMINI.value,
        api_model_name="gemini-3.8-flash",
        display_name="Google Gemini 3.8 Flash (Frontier Workhorse)",
        enabled=False,  # Candidate for Phase 7.2C qualification
        context_window=1048576,
        max_output_tokens=65536,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=True,
        supports_multimodal=True,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.075 / $0.30 per 1M tokens",
        account_specific_availability=None,
        account_eligibility_verified=False,
        is_deprecated=False,
        doc_reference="https://ai.google.dev/gemini-api/docs/models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "gemini-3.5-flash-lite": ModelInfo(
        model_id="gemini-3.5-flash-lite",
        provider_id=AIProviderID.GEMINI.value,
        api_model_name="gemini-3.5-flash-lite",
        display_name="Google Gemini 3.5 Flash-Lite (High Velocity)",
        enabled=False,
        context_window=1048576,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=False,
        supports_multimodal=True,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.0375 / $0.15 per 1M tokens",
        account_specific_availability=True,
        account_eligibility_verified=True,
        is_deprecated=False,
        doc_reference="https://ai.google.dev/gemini-api/docs/models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.EVALUATION_PENDING,
        allowed_task_categories=[],
        is_slow_async_only=False,
        avg_latency_ms=2874.1,
        max_observed_latency_ms=8367.9,
        restricted_domains=[],
        provisional_dev_tasks=[
            EducationalTaskCategory.SYLLABUS_EXTRACTION,
            EducationalTaskCategory.SIMPLE_EXPLANATION,
            EducationalTaskCategory.DETAILED_EXPLANATION,
            EducationalTaskCategory.ALTERNATIVE_EXPLANATION,
            EducationalTaskCategory.FOLLOW_UP_LEARNING,
            EducationalTaskCategory.NOTES_GENERATION,
            EducationalTaskCategory.UNDERSTANDING_CHECK_GENERATION,
            EducationalTaskCategory.QUESTION_GENERATION,
            EducationalTaskCategory.QUESTION_VALIDATION,
            EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
            EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
            EducationalTaskCategory.TARGETED_REVISION,
            EducationalTaskCategory.VISUAL_REVISION_GENERATION,
            EducationalTaskCategory.PYQ_EXTRACTION,
            EducationalTaskCategory.PYQ_MAPPING,
            EducationalTaskCategory.PYQ_ANSWER_GENERATION,
        ],
        task_evidence={
            "syllabus_extraction": TaskDomainEvidence(
                task=EducationalTaskCategory.SYLLABUS_EXTRACTION,
                status=TaskEvidenceStatus.PROVISIONAL_DEV_AUTHORIZED,
                evidence_summary="Phase 7.2C QUAL-SYL-007: 100% score, clean JSON, 0 hallucinated topics.",
                dev_authorized=True,
                prod_qualified=False,
            ),
            "detailed_explanation": TaskDomainEvidence(
                task=EducationalTaskCategory.DETAILED_EXPLANATION,
                status=TaskEvidenceStatus.PENDING_MANUAL_REVIEW,
                evidence_summary="Phase 7.2C QUAL-DET-001 & QUAL-EXAM-002: 100% automated; human review pending.",
                dev_authorized=True,
                prod_qualified=False,
            ),
            "notes_generation": TaskDomainEvidence(
                task=EducationalTaskCategory.NOTES_GENERATION,
                status=TaskEvidenceStatus.PENDING_MANUAL_REVIEW,
                evidence_summary="Phase 7.2C QUAL-NOT-008: 100% automated; human review pending.",
                dev_authorized=True,
                prod_qualified=False,
            ),
            "targeted_revision": TaskDomainEvidence(
                task=EducationalTaskCategory.TARGETED_REVISION,
                status=TaskEvidenceStatus.PENDING_MANUAL_REVIEW,
                evidence_summary="Phase 7.2C QUAL-REV-014: 100% automated; human review pending.",
                dev_authorized=True,
                prod_qualified=False,
            ),
            "question_validation": TaskDomainEvidence(
                task=EducationalTaskCategory.QUESTION_VALIDATION,
                status=TaskEvidenceStatus.PROVISIONAL_DEV_AUTHORIZED,
                evidence_summary="Phase 7.2C QUAL-MCQ-009: 100% score, structured JSON verdict.",
                dev_authorized=True,
                prod_qualified=False,
            ),
            "subjective_answer_evaluation": TaskDomainEvidence(
                task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                status=TaskEvidenceStatus.PROVISIONAL_DEV_AUTHORIZED,
                evidence_summary="Phase 7.2C QUAL-GRD-011 (5.0/5.0) & QUAL-CMOS-005 (W/L_P=4.0).",
                dev_authorized=True,
                prod_qualified=False,
            ),
        },
    ),
    "gemini-2.5-flash": ModelInfo(
        model_id="gemini-2.5-flash",
        provider_id=AIProviderID.GEMINI.value,
        api_model_name="gemini-2.5-flash",
        display_name="Google Gemini 2.5 Flash (Legacy Baseline)",
        enabled=True,
        context_window=1048576,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=True,
        supports_multimodal=True,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.075 / $0.30 per 1M tokens",
        account_specific_availability=True,
        account_eligibility_verified=True,
        is_deprecated=True,
        deprecation_notes="Active legacy baseline migrating to Gemini 3.x Flash series",
        doc_reference="https://ai.google.dev/gemini-api/docs/models/gemini",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.LEGACY_DEVELOPMENT_AUTHORIZED,
        allowed_task_categories=ALL_EDUCATIONAL_TASKS,
    ),
    "gemini-2.0-flash": ModelInfo(
        model_id="gemini-2.0-flash",
        provider_id=AIProviderID.GEMINI.value,
        api_model_name="gemini-2.0-flash",
        display_name="Google Gemini 2.0 Flash (Deprecated)",
        enabled=True,
        context_window=1048576,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=True,
        supports_multimodal=True,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.10 / $0.40 per 1M tokens",
        account_specific_availability=True,
        account_eligibility_verified=True,
        is_deprecated=True,
        deprecation_notes="Scheduled for shutdown in favor of Gemini 3.x",
        doc_reference="https://ai.google.dev/gemini-api/docs/models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.LEGACY_DEVELOPMENT_AUTHORIZED,
        allowed_task_categories=ALL_EDUCATIONAL_TASKS,
    ),
    "gemini-1.5-flash": ModelInfo(
        model_id="gemini-1.5-flash",
        provider_id=AIProviderID.GEMINI.value,
        api_model_name="gemini-1.5-flash",
        display_name="Google Gemini 1.5 Flash (Legacy)",
        enabled=True,
        context_window=1048576,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=False,
        supports_multimodal=True,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.075 / $0.30 per 1M tokens",
        account_specific_availability=True,
        account_eligibility_verified=True,
        is_deprecated=True,
        deprecation_notes="Legacy 1.5 series deprecated",
        doc_reference="https://ai.google.dev/gemini-api/docs/models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.LEGACY_DEVELOPMENT_AUTHORIZED,
        allowed_task_categories=ALL_EDUCATIONAL_TASKS,
    ),

    # --------------------------------------------------------------------------
    # Groq Models (Free-tier Candidate Models, Reference: console.groq.com/docs/models)
    # --------------------------------------------------------------------------
    "llama-3.3-70b-versatile": ModelInfo(
        model_id="llama-3.3-70b-versatile",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="llama-3.3-70b-versatile",
        display_name="Groq Llama 3.3 70B Versatile",
        enabled=False,  # Disabled for student routing pending Phase 7.2C qualification
        context_window=131072,
        max_output_tokens=32768,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=False,
        supports_multimodal=False,
        published_availability=False,
        published_free_tier=True,
        is_deprecated=True,
        deprecation_notes="Deprecated and decommissioned on Groq free/developer tier (Aug 16, 2026).",
        published_paid_pricing="$0.59 / $0.79 per 1M tokens (Developer Plan)",
        account_specific_availability=None,
        account_eligibility_verified=False,
        doc_reference="https://console.groq.com/docs/deprecations",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "llama-3.1-8b-instant": ModelInfo(
        model_id="llama-3.1-8b-instant",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="llama-3.1-8b-instant",
        display_name="Groq Llama 3.1 8B Instant",
        enabled=False,
        context_window=131072,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=False,
        supports_multimodal=False,
        published_availability=False,
        published_free_tier=True,
        is_deprecated=True,
        deprecation_notes="Deprecated and decommissioned on Groq free/developer tier (Aug 16, 2026).",
        published_paid_pricing="$0.05 / $0.08 per 1M tokens (Developer Plan)",
        account_specific_availability=None,
        account_eligibility_verified=False,
        doc_reference="https://console.groq.com/docs/deprecations",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "openai/gpt-oss-20b": ModelInfo(
        model_id="openai/gpt-oss-20b",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="openai/gpt-oss-20b",
        display_name="Groq OpenAI GPT-OSS 20B (Candidate)",
        enabled=False,
        context_window=131072,
        max_output_tokens=16384,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=True,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,
        restricted_domains=["cmos_circuits", "digital_electronics"],
        doc_reference="https://console.groq.com/docs/models",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "qwen/qwen3.8-27b": ModelInfo(
        model_id="qwen/qwen3.8-27b",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="qwen/qwen3.8-27b",
        display_name="Groq Qwen 3.8 27B (Candidate)",
        enabled=False,
        context_window=131072,
        max_output_tokens=16384,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=True,
        supports_multimodal=True,
        supports_vision=True,
        published_availability=True,
        published_free_tier=True,
        restricted_domains=["cmos_circuits", "digital_electronics"],
        doc_reference="https://console.groq.com/docs/models",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "meta-llama/llama-4-scout-17b-16e-instruct": ModelInfo(
        model_id="meta-llama/llama-4-scout-17b-16e-instruct",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="meta-llama/llama-4-scout-17b-16e-instruct",
        display_name="Groq Llama 4 Scout 17B (Deprecated)",
        enabled=False,
        context_window=131072,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=False,
        supports_multimodal=True,
        supports_vision=True,
        published_availability=False,
        published_free_tier=True,
        is_deprecated=True,
        deprecation_notes="Shut down on Groq on July 17, 2026.",
        doc_reference="https://console.groq.com/docs/deprecations",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "qwen-qwq-32b": ModelInfo(
        model_id="qwen-qwq-32b",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="qwen-qwq-32b",
        display_name="Groq Qwen QwQ 32B Reasoning",
        enabled=False,
        context_window=131072,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=True,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="Preview tier pricing",
        account_specific_availability=None,
        account_eligibility_verified=False,
        doc_reference="https://console.groq.com/docs/models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    # OpenAI GPT-OSS Open-Weight Models on Groq LPU (Reference: console.groq.com/docs/models)
    "openai/gpt-oss-120b": ModelInfo(
        model_id="openai/gpt-oss-120b",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="openai/gpt-oss-120b",
        display_name="OpenAI GPT-OSS 120B (Groq LPU)",
        enabled=False,  # Blocked from production routing; provisional dev only for non-hardware tasks
        context_window=131072,
        max_output_tokens=65536,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=True,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,  # Documented free plan limits: 30 RPM, 1,000 RPD, 8,000 TPM (6,000 TPM pooled)
        published_paid_pricing="$0.15 / $0.60 per 1M tokens (Developer Plan)",
        account_specific_availability=True,
        account_eligibility_verified=True,
        doc_reference="https://console.groq.com/docs/models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.EVALUATION_PENDING,
        allowed_task_categories=[],
        is_slow_async_only=False,
        avg_latency_ms=2368.5,
        max_observed_latency_ms=4134.1,
        restricted_domains=[
            AcademicDomain.CMOS_CIRCUITS.value,
            AcademicDomain.DIGITAL_ELECTRONICS.value,
            AcademicDomain.EMBEDDED_SYSTEMS.value,
        ],
        allowed_domains=[
            AcademicDomain.ALGORITHMS.value,
            AcademicDomain.MATHEMATICS.value,
            AcademicDomain.COMPUTER_SCIENCE.value,
        ],
        provisional_dev_tasks=[
            EducationalTaskCategory.DETAILED_EXPLANATION,
            EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
            EducationalTaskCategory.QUESTION_VALIDATION,
        ],
        task_evidence={
            "question_validation": TaskDomainEvidence(
                task=EducationalTaskCategory.QUESTION_VALIDATION,
                status=TaskEvidenceStatus.PROVISIONAL_DEV_AUTHORIZED,
                evidence_summary="Phase 7.2C QUAL-MCQ-009 & QUAL-AMB-010: 100% score, clean JSON verdicts.",
                dev_authorized=True,
                prod_qualified=False,
            ),
            "subjective_answer_evaluation": TaskDomainEvidence(
                task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                status=TaskEvidenceStatus.DOMAIN_RESTRICTED,
                evidence_summary="Passed ODE/Bellman-Ford/Grading (5.0, 3.0, 5.0 alt); FAILED QUAL-CMOS-005 (NMOS series error).",
                dev_authorized=True,
                prod_qualified=False,
                restricted_domains=[
                    AcademicDomain.CMOS_CIRCUITS.value,
                    AcademicDomain.DIGITAL_ELECTRONICS.value,
                    AcademicDomain.EMBEDDED_SYSTEMS.value,
                ],
            ),
        },
    ),
    "openai/gpt-oss-20b": ModelInfo(
        model_id="openai/gpt-oss-20b",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="openai/gpt-oss-20b",
        display_name="OpenAI GPT-OSS 20B (Groq LPU)",
        enabled=False,  # Blocked from student routing pending Phase 7.2C qualification
        context_window=131072,
        max_output_tokens=65536,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=True,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,  # Documented free plan limits: 30 RPM, 1,000 RPD, 8,000 TPM
        published_paid_pricing="$0.075 / $0.30 per 1M tokens (Developer Plan)",
        account_specific_availability=None,
        account_eligibility_verified=False,
        doc_reference="https://console.groq.com/docs/models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "qwen/qwen3.8-27b": ModelInfo(
        model_id="qwen/qwen3.8-27b",
        provider_id=AIProviderID.GROQ.value,
        api_model_name="qwen/qwen3.8-27b",
        display_name="Qwen 3.8 27B Vision-Language Reasoning (Groq LPU)",
        enabled=False,
        context_window=131072,
        max_output_tokens=16384,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=True,
        supports_multimodal=True,
        published_availability=True,
        published_free_tier=True,  # 30 RPM, 1,000 RPD, 8,000 TPM
        published_paid_pricing="Preview tier pricing",
        account_specific_availability=None,
        account_eligibility_verified=False,
        doc_reference="https://console.groq.com/docs/models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),

    # --------------------------------------------------------------------------
    # OpenRouter Models (Explicit Free-Tier Endpoints with :free suffix)
    # Reference: https://openrouter.ai/collections/free-models
    # --------------------------------------------------------------------------
    "meta-llama/llama-3.3-70b-instruct:free": ModelInfo(
        model_id="meta-llama/llama-3.3-70b-instruct:free",
        provider_id=AIProviderID.OPENROUTER.value,
        api_model_name="meta-llama/llama-3.3-70b-instruct:free",
        display_name="OpenRouter Llama 3.3 70B Instruct (Free)",
        enabled=False,
        context_window=131072,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=False,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.00 (Free endpoint)",
        account_specific_availability=None,
        account_eligibility_verified=False,
        doc_reference="https://openrouter.ai/models/meta-llama/llama-3.3-70b-instruct:free",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "google/gemma-4-31b-it:free": ModelInfo(
        model_id="google/gemma-4-31b-it:free",
        provider_id=AIProviderID.OPENROUTER.value,
        api_model_name="google/gemma-4-31b-it:free",
        display_name="OpenRouter Google Gemma 4 31B Instruct (Free)",
        enabled=False,
        context_window=262144,
        max_output_tokens=32768,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=True,
        supports_multimodal=True,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.00 (Free endpoint)",
        account_specific_availability=True,
        account_eligibility_verified=True,
        doc_reference="https://openrouter.ai/models/google/gemma-4-31b-it:free",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "nvidia/nemotron-3-ultra-550b-a55b:free": ModelInfo(
        model_id="nvidia/nemotron-3-ultra-550b-a55b:free",
        provider_id=AIProviderID.OPENROUTER.value,
        api_model_name="nvidia/nemotron-3-ultra-550b-a55b:free",
        display_name="OpenRouter NVIDIA Nemotron 3 Ultra 550B (Free)",
        enabled=False,
        context_window=1000000,
        max_output_tokens=65536,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=True,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.00 (Free endpoint)",
        account_specific_availability=True,
        account_eligibility_verified=True,
        doc_reference="https://openrouter.ai/models/nvidia/nemotron-3-ultra-550b-a55b:free",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.EVALUATION_PENDING,
        allowed_task_categories=[],
        is_slow_async_only=True,
        avg_latency_ms=29373.5,
        max_observed_latency_ms=75773.4,
        restricted_domains=[],
        provisional_dev_tasks=[
            EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
            EducationalTaskCategory.QUESTION_VALIDATION,
            EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        ],
        task_evidence={
            "question_validation": TaskDomainEvidence(
                task=EducationalTaskCategory.QUESTION_VALIDATION,
                status=TaskEvidenceStatus.PROVISIONAL_DEV_AUTHORIZED,
                evidence_summary="Phase 7.2C QUAL-MCQ-009 & QUAL-AMB-010: 100% score, clean JSON.",
                dev_authorized=True,
                prod_qualified=False,
            ),
            "subjective_answer_evaluation": TaskDomainEvidence(
                task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                status=TaskEvidenceStatus.PROVISIONAL_DEV_AUTHORIZED,
                evidence_summary="Phase 7.2C ODE, Bellman-Ford, CMOS (4.0), Grading (5.0, 5.0 alt) passed; avg latency 29.37s.",
                dev_authorized=True,
                prod_qualified=False,
            ),
            "detailed_explanation": TaskDomainEvidence(
                task=EducationalTaskCategory.DETAILED_EXPLANATION,
                status=TaskEvidenceStatus.PENDING_MANUAL_REVIEW,
                evidence_summary="Phase 7.2C QUAL-EMB-006 Cortex-M: 100% automated, 75.8s latency; async only.",
                dev_authorized=True,
                prod_qualified=False,
            ),
        },
    ),
    "openrouter/free": ModelInfo(
        model_id="openrouter/free",
        provider_id=AIProviderID.OPENROUTER.value,
        api_model_name="openrouter/free",
        display_name="OpenRouter Auto Free Router",
        enabled=False,
        context_window=131072,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=False,
        supports_multimodal=True,
        published_availability=True,
        published_free_tier=True,
        published_paid_pricing="$0.00 (Auto free router)",
        account_specific_availability=None,
        account_eligibility_verified=False,
        doc_reference="https://openrouter.ai/collections/free-models",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "deepseek/deepseek-r1:free": ModelInfo(
        model_id="deepseek/deepseek-r1:free",
        provider_id=AIProviderID.OPENROUTER.value,
        api_model_name="deepseek/deepseek-r1:free",
        display_name="OpenRouter DeepSeek R1 (Free)",
        enabled=False,
        context_window=65536,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=True,
        supports_multimodal=False,
        published_free_tier=True,
        account_eligibility_verified=False,
        doc_reference="https://openrouter.ai/models/deepseek/deepseek-r1:free",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "qwen/qwen-2.5-coder-32b-instruct:free": ModelInfo(
        model_id="qwen/qwen-2.5-coder-32b-instruct:free",
        provider_id=AIProviderID.OPENROUTER.value,
        api_model_name="qwen/qwen-2.5-coder-32b-instruct:free",
        display_name="OpenRouter Qwen 2.5 Coder 32B (Free)",
        enabled=False,
        context_window=32768,
        max_output_tokens=8192,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=False,
        supports_multimodal=False,
        published_free_tier=True,
        account_eligibility_verified=False,
        doc_reference="https://openrouter.ai/models/qwen/qwen-2.5-coder-32b-instruct:free",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),

    # --------------------------------------------------------------------------
    # Cloudflare Workers AI Models (Phase 12B.1 — Disabled by default)
    # Reference: https://developers.cloudflare.com/workers-ai/models/
    # --------------------------------------------------------------------------
    "@cf/google/gemma-4-26b-a4b-it": ModelInfo(
        model_id="@cf/google/gemma-4-26b-a4b-it",
        provider_id=AIProviderID.CLOUDFLARE.value,
        api_model_name="@cf/google/gemma-4-26b-a4b-it",
        display_name="Cloudflare Gemma 4 26B (Workers Free Candidate)",
        enabled=False,
        context_window=131072,
        max_output_tokens=4096,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=True,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,
        requires_paid_plan=False,
        privacy_retention_policy="zero_data_retention",
        privacy_training_policy="no_training",
        allowed_privacy_classes=[
            PrivacyClassification.SYNTHETIC_EVALUATION,
            PrivacyClassification.GENERAL_PUBLIC_ACADEMIC,
            PrivacyClassification.USER_PROVIDED_ACADEMIC,
            PrivacyClassification.PRIVATE_RESTRICTED,
        ],
        neurons_per_1k_input_tokens=20.0,
        neurons_per_1k_output_tokens=60.0,
        doc_reference="https://developers.cloudflare.com/workers-ai/models/",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "@cf/zai-org/glm-4.7-flash": ModelInfo(
        model_id="@cf/zai-org/glm-4.7-flash",
        provider_id=AIProviderID.CLOUDFLARE.value,
        api_model_name="@cf/zai-org/glm-4.7-flash",
        display_name="Cloudflare GLM 4.7 Flash (Workers Free Candidate)",
        enabled=False,
        context_window=131072,
        max_output_tokens=4096,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=False,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,
        requires_paid_plan=False,
        privacy_retention_policy="zero_data_retention",
        privacy_training_policy="no_training",
        allowed_privacy_classes=[
            PrivacyClassification.SYNTHETIC_EVALUATION,
            PrivacyClassification.GENERAL_PUBLIC_ACADEMIC,
            PrivacyClassification.USER_PROVIDED_ACADEMIC,
            PrivacyClassification.PRIVATE_RESTRICTED,
        ],
        neurons_per_1k_input_tokens=15.0,
        neurons_per_1k_output_tokens=45.0,
        doc_reference="https://developers.cloudflare.com/workers-ai/models/",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "@cf/nvidia/nemotron-3-120b-a12b": ModelInfo(
        model_id="@cf/nvidia/nemotron-3-120b-a12b",
        provider_id=AIProviderID.CLOUDFLARE.value,
        api_model_name="@cf/nvidia/nemotron-3-120b-a12b",
        display_name="Cloudflare Nemotron 3 120B (Workers Free Candidate)",
        enabled=False,
        context_window=131072,
        max_output_tokens=4096,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=True,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,
        requires_paid_plan=False,
        privacy_retention_policy="zero_data_retention",
        privacy_training_policy="no_training",
        allowed_privacy_classes=[
            PrivacyClassification.SYNTHETIC_EVALUATION,
            PrivacyClassification.GENERAL_PUBLIC_ACADEMIC,
            PrivacyClassification.USER_PROVIDED_ACADEMIC,
            PrivacyClassification.PRIVATE_RESTRICTED,
        ],
        neurons_per_1k_input_tokens=30.0,
        neurons_per_1k_output_tokens=90.0,
        doc_reference="https://developers.cloudflare.com/workers-ai/models/",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "@cf/meta/llama-3.1-8b-instruct": ModelInfo(
        model_id="@cf/meta/llama-3.1-8b-instruct",
        provider_id=AIProviderID.CLOUDFLARE.value,
        api_model_name="@cf/meta/llama-3.1-8b-instruct",
        display_name="Cloudflare Llama 3.1 8B Instruct (Workers Free Candidate)",
        enabled=False,
        context_window=128000,
        max_output_tokens=4096,
        supports_structured_json=True,
        supports_native_json_schema=False,
        supports_reasoning=False,
        supports_multimodal=False,
        published_availability=True,
        published_free_tier=True,
        requires_paid_plan=False,
        privacy_retention_policy="zero_data_retention",
        privacy_training_policy="no_training",
        allowed_privacy_classes=[
            PrivacyClassification.SYNTHETIC_EVALUATION,
            PrivacyClassification.GENERAL_PUBLIC_ACADEMIC,
            PrivacyClassification.USER_PROVIDED_ACADEMIC,
            PrivacyClassification.PRIVATE_RESTRICTED,
        ],
        neurons_per_1k_input_tokens=10.0,
        neurons_per_1k_output_tokens=30.0,
        doc_reference="https://developers.cloudflare.com/workers-ai/models/",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.NOT_EVALUATED,
        allowed_task_categories=[],
    ),
    "@cf/zai-org/glm-5.2": ModelInfo(
        model_id="@cf/zai-org/glm-5.2",
        provider_id=AIProviderID.CLOUDFLARE.value,
        api_model_name="@cf/zai-org/glm-5.2",
        display_name="Cloudflare GLM 5.2 (Workers Paid Only — Blocked)",
        enabled=False,
        context_window=131072,
        max_output_tokens=4096,
        supports_structured_json=True,
        published_availability=True,
        published_free_tier=False,
        requires_paid_plan=True,
        published_paid_pricing="Requires Cloudflare Workers Paid plan ($5/mo+)",
        doc_reference="https://developers.cloudflare.com/changelog/post/2026-07-28-models-require-workers-paid/",
        metadata_verification_date="2026-12-03",
        qualification_status=ModelQualificationStatus.DISABLED,
        allowed_task_categories=[],
    ),

    # --------------------------------------------------------------------------
    # Mock Academic Engine (Offline Testing / Development ONLY)
    # --------------------------------------------------------------------------
    "mock-academic-engine": ModelInfo(
        model_id="mock-academic-engine",
        provider_id=AIProviderID.MOCK.value,
        api_model_name="MockAcademicEngine",
        display_name="Mock Academic Engine (Offline / Tests)",
        enabled=True,
        context_window=None,
        max_output_tokens=None,
        supports_structured_json=True,
        supports_native_json_schema=True,
        supports_reasoning=False,
        supports_multimodal=False,
        published_free_tier=True,
        account_eligibility_verified=True,
        doc_reference="Local codebase",
        metadata_verification_date="2026-11-28",
        qualification_status=ModelQualificationStatus.MOCK_ONLY,
        allowed_task_categories=ALL_EDUCATIONAL_TASKS,
    ),
}


class ModelRegistry:
    """Registry managing model catalogue access, validation, and permissions."""

    @classmethod
    def get(cls, model_id: str) -> Optional[ModelInfo]:
        """Looks up a model by exact model_id or api_model_name."""
        if model_id in _MODEL_CATALOGUE:
            return _MODEL_CATALOGUE[model_id]
        for info in _MODEL_CATALOGUE.values():
            if info.api_model_name == model_id:
                return info
        return None

    @classmethod
    def list_models(
        cls,
        provider_id: Optional[str] = None,
        free_tier_only: bool = False,
        enabled_only: bool = False,
    ) -> List[ModelInfo]:
        """Lists models matching the specified filters."""
        results = []
        for info in _MODEL_CATALOGUE.values():
            if provider_id and info.provider_id != provider_id:
                continue
            if free_tier_only and not info.published_free_tier:
                continue
            if enabled_only and not info.enabled:
                continue
            results.append(info)
        return results

    @classmethod
    def list_all(cls) -> List[ModelInfo]:
        """Returns all registered models."""
        return list(_MODEL_CATALOGUE.values())

    @classmethod
    def is_permitted(cls, model_id: str, free_only: bool = True) -> bool:
        """Checks if a model is registered and satisfies free-tier restrictions."""
        info = cls.get(model_id)
        if not info:
            return False
        if free_only and (not info.published_free_tier or info.requires_paid_plan):
            return False
        return True

    @classmethod
    def is_qualified(cls, model_id: str, task: EducationalTaskCategory, allow_legacy: bool = True) -> bool:
        """Checks if a model is authorized/qualified for the specified educational task."""
        info = cls.get(model_id)
        if not info:
            return False

        if info.qualification_status == ModelQualificationStatus.MOCK_ONLY:
            # Mock engine is only qualified for mock/offline testing mode
            return True

        if info.qualification_status == ModelQualificationStatus.TASK_QUALIFIED:
            return task in info.allowed_task_categories

        if allow_legacy and info.qualification_status == ModelQualificationStatus.LEGACY_DEVELOPMENT_AUTHORIZED:
            return task in info.allowed_task_categories

        return False

    @classmethod
    def is_eligible_for_context(
        cls,
        model_id: str,
        context: AIOperationContext,
        env_tier: AuthorizationEnvironment,
    ) -> Tuple[bool, str]:
        """Quality-first eligibility check evaluating authorization tier, task evidence,
        domain restrictions, unknown-domain safety, and latency suitability.
        """
        info = cls.get(model_id)
        if not info:
            return False, f"Model '{model_id}' not found in registry."

        if model_id in (context.exclude_models or []):
            return False, f"Model '{model_id}' excluded for independent verification."

        if info.qualification_status == ModelQualificationStatus.MOCK_ONLY:
            if env_tier == AuthorizationEnvironment.MOCK:
                return True, "mock"
            return False, "Mock engine prohibited in live modes."

        # 0. Deprecation & paid-plan safeguards
        if (
            info.is_deprecated
            and not context.bypass_qualification_check
            and info.qualification_status != ModelQualificationStatus.TASK_QUALIFIED
        ):
            return False, f"Model '{model_id}' is deprecated: {info.deprecation_notes or 'decommissioned'}."

        from app.core.config import settings
        if getattr(settings, "AI_FREE_ONLY", True) and (not info.published_free_tier or info.requires_paid_plan):
            return False, f"Model '{model_id}' requires a paid plan and is blocked under AI_FREE_ONLY."

        # 0b. Privacy & source-material policy check (retention & training treated separately)
        is_private_or_user_material = (
            context.contains_private_source_material
            or context.privacy_classification in (
                PrivacyClassification.USER_PROVIDED_ACADEMIC,
                PrivacyClassification.PRIVATE_RESTRICTED,
            )
        )
        if is_private_or_user_material:
            if not context.source_consent_granted:
                return False, "Source access consent is required before transmitting user-provided or private academic material."
            if context.privacy_classification not in (info.allowed_privacy_classes or []):
                return False, f"Model '{model_id}' is not cleared for privacy classification '{context.privacy_classification.value}'."
            if info.privacy_training_policy != "no_training":
                return False, f"Model '{model_id}' training policy ('{info.privacy_training_policy}') does not guarantee no-training for private source material."

        # 0c. Context & output token budget suitability
        if context.required_context_tokens and info.context_window and context.required_context_tokens > info.context_window:
            return False, f"Model '{model_id}' context window ({info.context_window}) is smaller than required ({context.required_context_tokens})."
        if context.output_token_budget and info.max_output_tokens and context.output_token_budget > info.max_output_tokens:
            return False, f"Model '{model_id}' max_output_tokens ({info.max_output_tokens}) is smaller than requested ({context.output_token_budget})."

        # 1. Domain restriction & allowlist checks (survive automatic failover)
        if context.academic_domain.value in (info.restricted_domains or []):
            return False, f"Model '{model_id}' is domain-restricted for '{context.academic_domain.value}'."
        if info.allowed_domains and not context.bypass_qualification_check:
            if context.academic_domain.value not in info.allowed_domains:
                return False, f"Model '{model_id}' is restricted to demonstrated domains {info.allowed_domains} (not '{context.academic_domain.value}')."

        # 2. Unknown domain guard: if domain is UNKNOWN and model has critical domain restrictions,
        # do not assume eligibility for high-risk or critical reasoning tasks
        critical_tasks = {
            EducationalTaskCategory.QUESTION_VALIDATION,
            EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
            EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        }
        if (
            context.academic_domain == AcademicDomain.UNKNOWN
            and info.restricted_domains
            and (context.risk_level == EducationalRiskLevel.HIGH or context.task in critical_tasks)
        ):
            return False, f"Model '{model_id}' has domain restrictions and cannot be used for critical task '{context.task.value}' when academic domain is unknown."

        # 3. Latency suitability check (exclude slow async-only models from synchronous interactive requests)
        if context.is_interactive and info.is_slow_async_only:
            return False, f"Model '{model_id}' is marked async-only (avg {info.avg_latency_ms}ms) and unsuitable for interactive requests."
        if context.max_latency_ms and info.avg_latency_ms and info.avg_latency_ms > context.max_latency_ms:
            return False, f"Model '{model_id}' avg latency ({info.avg_latency_ms}ms) exceeds max_latency_ms ({context.max_latency_ms}ms)."

        # 4. Required capabilities check
        for cap in (context.required_capabilities or []):
            if cap == "structured_json" and not info.supports_structured_json:
                return False, f"Model '{model_id}' lacks structured_json capability."
            if cap == "native_json_schema" and not info.supports_native_json_schema:
                return False, f"Model '{model_id}' lacks native_json_schema capability."
            if cap == "reasoning" and not info.supports_reasoning:
                return False, f"Model '{model_id}' lacks reasoning capability."
            if cap == "vision" and not (info.supports_vision or info.supports_multimodal):
                return False, f"Model '{model_id}' lacks vision capability."

        # 5. Authorization environment tier check (Production vs Restricted Dev)
        if context.bypass_qualification_check:
            return True, "bypass_for_benchmark"

        if env_tier == AuthorizationEnvironment.PRODUCTION:
            if info.qualification_status == ModelQualificationStatus.TASK_QUALIFIED and context.task in info.allowed_task_categories:
                return True, "production_qualified"
            return False, f"Model '{model_id}' is not TASK_QUALIFIED for '{context.task.value}' in production mode (status={info.qualification_status.value})."

        if env_tier == AuthorizationEnvironment.RESTRICTED_DEV:
            if info.qualification_status == ModelQualificationStatus.TASK_QUALIFIED and context.task in info.allowed_task_categories:
                return True, "production_qualified"
            if context.task in (info.provisional_dev_tasks or []):
                return True, "provisional_dev_authorized"
            if info.qualification_status == ModelQualificationStatus.LEGACY_DEVELOPMENT_AUTHORIZED and context.task in info.allowed_task_categories:
                return True, "legacy_dev_authorized"
            return False, f"Model '{model_id}' is not authorized for '{context.task.value}' in restricted_dev mode."

        return False, f"Unsupported authorization environment '{env_tier}'."

    @classmethod
    def update_qualification(
        cls,
        model_id: str,
        new_status: Optional[ModelQualificationStatus] = None,
        allowed_tasks: Optional[List[EducationalTaskCategory]] = None,
        status: Optional[ModelQualificationStatus] = None,
        score: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> bool:
        """Updates model qualification metadata from benchmark evaluation results."""
        info = cls.get(model_id)
        if not info:
            return False
        effective_status = new_status or status
        if effective_status is not None:
            info.qualification_status = effective_status
        if allowed_tasks is not None:
            info.allowed_task_categories = allowed_tasks
        return True
