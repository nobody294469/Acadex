"""Task-Aware AI Router managing mode enforcement, provider selection, and free-first safety.
"""

import logging
from typing import TypeVar, Type, Optional, Tuple, Any, List, Dict
from pydantic import BaseModel

from app.core.config import settings
from app.services.ai.types import (
    AIMode,
    AIProviderID,
    AcademicDomain,
    AuthorizationEnvironment,
    EducationalTaskCategory,
    AIResponseMetadata,
)
from app.services.ai.errors import (
    AIUnavailableError,
    ProviderNotConfiguredError,
    ModelNotPermittedError,
    EducationalQualificationRequiredError,
    FreeTierEligibilityError,
)
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.registry import ProviderRegistry

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger("studiy.ai.router")


class AIRouter:
    """Central router managing task-to-provider dispatching, execution mode enforcement,
    domain-aware routing policies, and free-tier model safety.
    """

    # Configurable Task-Specific Development & Qualification Routing Policies
    TASK_ROUTING_POLICIES: Dict[EducationalTaskCategory, List[Tuple[str, str]]] = {
        EducationalTaskCategory.SYLLABUS_EXTRACTION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.SIMPLE_EXPLANATION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.DETAILED_EXPLANATION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
            (AIProviderID.GROQ.value, "openai/gpt-oss-120b"),
            (AIProviderID.OPENROUTER.value, "nvidia/nemotron-3-ultra-550b-a55b:free"),
        ],
        EducationalTaskCategory.ALTERNATIVE_EXPLANATION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
            (AIProviderID.GROQ.value, "openai/gpt-oss-120b"),
            (AIProviderID.OPENROUTER.value, "nvidia/nemotron-3-ultra-550b-a55b:free"),
        ],
        EducationalTaskCategory.FOLLOW_UP_LEARNING: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.NOTES_GENERATION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.UNDERSTANDING_CHECK_GENERATION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.QUESTION_GENERATION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
            (AIProviderID.GROQ.value, "openai/gpt-oss-120b"),
            (AIProviderID.OPENROUTER.value, "nvidia/nemotron-3-ultra-550b-a55b:free"),
        ],
        EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION: [
            (AIProviderID.GROQ.value, "openai/gpt-oss-120b"),
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
            (AIProviderID.OPENROUTER.value, "nvidia/nemotron-3-ultra-550b-a55b:free"),
        ],
        EducationalTaskCategory.QUESTION_VALIDATION: [
            (AIProviderID.GROQ.value, "openai/gpt-oss-120b"),
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
            (AIProviderID.OPENROUTER.value, "nvidia/nemotron-3-ultra-550b-a55b:free"),
        ],
        EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION: [
            (AIProviderID.GROQ.value, "openai/gpt-oss-120b"),
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
            (AIProviderID.OPENROUTER.value, "nvidia/nemotron-3-ultra-550b-a55b:free"),
        ],
        EducationalTaskCategory.TARGETED_REVISION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.VISUAL_REVISION_GENERATION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.PYQ_EXTRACTION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.PYQ_MAPPING: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
        EducationalTaskCategory.PYQ_ANSWER_GENERATION: [
            (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
        ],
    }

    @classmethod
    def infer_academic_domain(
        cls,
        subject_name: Optional[str] = None,
        unit_title: Optional[str] = None,
        topic_title: Optional[str] = None,
    ) -> AcademicDomain:
        """Deterministically maps curriculum metadata to an AcademicDomain without extra AI calls."""
        combined = " ".join(
            part.strip().lower() for part in (subject_name, unit_title, topic_title) if part
        )
        if not combined:
            return AcademicDomain.UNKNOWN

        if any(k in combined for k in ("cmos", "vlsi", "pull-up", "pull-down", "mosfet")):
            return AcademicDomain.CMOS_CIRCUITS
        if any(k in combined for k in ("digital electronics", "digital logic", "logic gate", "flip-flop", "combinational", "sequential circuit", "circuit")):
            return AcademicDomain.DIGITAL_ELECTRONICS
        if any(k in combined for k in (
            "embedded", "cortex-m", "arm cortex", "cortex", "arm7", "lpc2148",
            "stm32", "cmsis", "microcontroller", "interrupt", "nvic", "gpio",
            "peripheral", "rtos", "isr", "uart", "spi", "i2c", "pwm", "adc", "dac",
        )):
            return AcademicDomain.EMBEDDED_SYSTEMS
        if any(k in combined for k in ("math", "calculus", "differential", "algebra", "eigen", "integral", "probability", "statistics")):
            return AcademicDomain.MATHEMATICS
        if any(k in combined for k in ("algorithm", "daa", "knapsack", "dijkstra", "bellman", "complexity", "recurrence", "data structure")):
            return AcademicDomain.ALGORITHMS
        if any(k in combined for k in ("database", "dbms", "sql", "2pl", "acid", "transaction", "normalization")):
            return AcademicDomain.DATABASE_SYSTEMS
        if any(k in combined for k in ("operating system", "deadlock", "paging", "virtual memory", "scheduling", "semaphore")):
            return AcademicDomain.OPERATING_SYSTEMS
        if any(k in combined for k in ("network", "tcp", "udp", "ip", "routing", "osi", "http")):
            return AcademicDomain.COMPUTER_NETWORKS
        if any(k in combined for k in ("automata", "dfa", "nfa", "turing", "formal language", "grammar")):
            return AcademicDomain.AUTOMATA_THEORY
        if any(k in combined for k in ("computer", "software", "programming", "python", "java")):
            return AcademicDomain.COMPUTER_SCIENCE

        return AcademicDomain.GENERAL

    @classmethod
    def get_candidate_chain_for_task(
        cls,
        task: EducationalTaskCategory,
        domain: AcademicDomain = AcademicDomain.UNKNOWN,
    ) -> List[Tuple[str, str]]:
        """Returns the ordered (provider_id, model_id) candidate policy for a task and domain."""
        if domain in (AcademicDomain.CMOS_CIRCUITS, AcademicDomain.DIGITAL_ELECTRONICS):
            return [
                (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
                (AIProviderID.OPENROUTER.value, "nvidia/nemotron-3-ultra-550b-a55b:free"),
            ]
        if domain == AcademicDomain.EMBEDDED_SYSTEMS:
            return [
                (AIProviderID.GEMINI.value, "gemini-3.5-flash-lite"),
                (AIProviderID.OPENROUTER.value, "nvidia/nemotron-3-ultra-550b-a55b:free"),
            ]
        return list(cls.TASK_ROUTING_POLICIES.get(task, [(AIProviderID.GEMINI.value, "gemini-3.5-flash-lite")]))

    @classmethod
    def get_execution_mode(cls) -> AIMode:
        """Determines the effective AI execution mode from settings."""
        mode_str = getattr(settings, "AI_MODE", None)
        if mode_str:
            clean = mode_str.strip().lower()
            if clean in ("mock", "demo", "testing"):
                return AIMode.MOCK
            if clean in ("restricted_dev_live", "restricted_dev", "dev_live"):
                return AIMode.RESTRICTED_DEV_LIVE
            if clean in ("live", "production"):
                return AIMode.LIVE
            if clean in ("unavailable", "disabled"):
                return AIMode.UNAVAILABLE

        # If AI_MODE is not explicitly specified, default to LIVE if Gemini key is present, else MOCK
        if settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip():
            return AIMode.LIVE
        return AIMode.MOCK

    @classmethod
    def get_authorization_environment(cls, mode_override: Optional[AIMode] = None) -> AuthorizationEnvironment:
        """Separates Mock, Restricted Live Development, and Production authorization tiers."""
        mode = mode_override or cls.get_execution_mode()
        if mode == AIMode.MOCK:
            return AuthorizationEnvironment.MOCK
        if mode == AIMode.RESTRICTED_DEV_LIVE:
            return AuthorizationEnvironment.RESTRICTED_DEV

        env = (getattr(settings, "ENVIRONMENT", "development") or "development").strip().lower()
        tier = (getattr(settings, "AI_AUTHORIZATION_TIER", "") or "").strip().lower()
        if env == "production" or tier == "production":
            return AuthorizationEnvironment.PRODUCTION
        if tier == "restricted_dev" or env in ("development", "testing"):
            return AuthorizationEnvironment.RESTRICTED_DEV
        return AuthorizationEnvironment.PRODUCTION

    @classmethod
    def resolve_provider_and_model(
        cls,
        task: Optional[EducationalTaskCategory] = None,
        requested_provider: Optional[str] = None,
        requested_model: Optional[str] = None,
    ) -> Tuple[str, str]:
        """Resolves the appropriate (provider_id, model_id) tuple based on execution mode,
        task category, and free-tier permissions.
        """
        mode = cls.get_execution_mode()

        if mode == AIMode.UNAVAILABLE:
            raise AIUnavailableError(
                "AI generation is currently disabled or unavailable. Previously saved study resources remain accessible."
            )

        if mode == AIMode.MOCK:
            return AIProviderID.MOCK.value, "mock-academic-engine"

        # --- LIVE EXECUTION MODE ---
        free_only = getattr(settings, "AI_FREE_ONLY", True)

        # 1. Explicit provider/model request (e.g. for controlled candidate testing)
        if requested_provider and requested_model:
            model_info = ModelRegistry.get(requested_model)
            if not model_info:
                raise ModelNotPermittedError(f"Model '{requested_model}' is not registered in the system model catalogue.")
            if free_only and not model_info.published_free_tier:
                raise FreeTierEligibilityError(f"Model '{requested_model}' is not verified as free-tier eligible in free-only mode.")
            provider = ProviderRegistry.get(requested_provider)
            if not provider or not provider.is_configured():
                raise ProviderNotConfiguredError(f"Requested provider '{requested_provider}' is not configured with valid credentials.")
            return requested_provider, requested_model

        # 2. Default task routing for student-facing features
        # For Phase 7.2A, Gemini is the primary authorized live provider.
        gemini_provider = ProviderRegistry.get(AIProviderID.GEMINI.value)
        gemini_enabled = getattr(settings, "GEMINI_ENABLED", True)

        if gemini_enabled and gemini_provider and gemini_provider.is_configured():
            target_model = getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")
            model_info = ModelRegistry.get(target_model)
            if model_info and task and not ModelRegistry.is_qualified(target_model, task):
                raise EducationalQualificationRequiredError(
                    f"Model '{target_model}' has not been qualified for educational task '{task.value}'."
                )
            return AIProviderID.GEMINI.value, target_model

        # Check secondary configured providers if explicitly enabled
        groq_enabled = getattr(settings, "GROQ_ENABLED", False)
        groq_provider = ProviderRegistry.get(AIProviderID.GROQ.value)
        if groq_enabled and groq_provider and groq_provider.is_configured():
            target_model = getattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile")
            model_info = ModelRegistry.get(target_model)
            if model_info and task and not ModelRegistry.is_qualified(target_model, task):
                # Candidate models are kept disabled for student routing until Phase 7.2C qualification
                raise EducationalQualificationRequiredError(
                    f"Groq candidate model '{target_model}' has not completed educational evaluation for task '{task.value}'. "
                    f"Qualification is scheduled for Phase 7.2C."
                )
            return AIProviderID.GROQ.value, target_model

        openrouter_enabled = getattr(settings, "OPENROUTER_ENABLED", False)
        openrouter_provider = ProviderRegistry.get(AIProviderID.OPENROUTER.value)
        if openrouter_enabled and openrouter_provider and openrouter_provider.is_configured():
            target_model = getattr(settings, "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
            model_info = ModelRegistry.get(target_model)
            if model_info and task and not ModelRegistry.is_qualified(target_model, task):
                raise EducationalQualificationRequiredError(
                    f"OpenRouter candidate model '{target_model}' has not completed educational evaluation for task '{task.value}'. "
                    f"Qualification is scheduled for Phase 7.2C."
                )
            return AIProviderID.OPENROUTER.value, target_model

        # Live mode was requested, but no live provider is enabled/configured.
        # Strict rule: NEVER silently fallback to mock in live mode!
        raise ProviderNotConfiguredError(
            "Live AI mode is active, but no cloud AI provider (Gemini, Groq, OpenRouter) is configured with credentials. "
            "Configure GEMINI_API_KEY in your environment, or set AI_MODE=mock for local offline testing."
        )

    @classmethod
    async def generate_text(
        cls,
        system_prompt: str,
        user_prompt: str,
        task: Optional[EducationalTaskCategory] = None,
        provider_id: Optional[str] = None,
        model_id: Optional[str] = None,
        student_id: Optional[int] = None,
        subject_id: Optional[int] = None,
        idempotency_key: Optional[str] = None,
        session: Optional[Any] = None,
        **kwargs: Any
    ) -> Tuple[str, AIResponseMetadata]:
        if provider_id and model_id:
            resolved_pid, resolved_mid = cls.resolve_provider_and_model(task, provider_id, model_id)
            provider = ProviderRegistry.get(resolved_pid)
            if not provider:
                raise AIUnavailableError(f"Provider '{resolved_pid}' could not be loaded.")
            return await provider.generate_text(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                model=resolved_mid,
                **kwargs
            )

        import uuid
        from app.services.ai.execution_controller import AIExecutionController
        from app.services.ai.types import AIOperationContext

        existing_context = kwargs.pop("context", None)
        max_total_tokens = kwargs.pop("max_total_tokens", None)
        if max_total_tokens is None:
            max_total_tokens = kwargs.pop("max_operation_tokens", None)
        if existing_context is not None:
            context = existing_context
            if max_total_tokens is not None and context.max_tokens is None:
                context.max_tokens = max_total_tokens
                context.remaining_token_budget = max_total_tokens
        else:
            resolved_task = task or EducationalTaskCategory.SIMPLE_EXPLANATION
            subj_name = kwargs.pop("subject_name", None)
            u_title = kwargs.pop("unit_title", None)
            t_title = kwargs.pop("topic_title", None)
            explicit_domain = kwargs.pop("academic_domain", None)
            domain = explicit_domain or cls.infer_academic_domain(subj_name, u_title, t_title)
            context = AIOperationContext(
                operation_id=kwargs.pop("correlation_id", None) or str(uuid.uuid4()),
                student_id=student_id,
                subject_id=subject_id,
                task=resolved_task,
                academic_domain=domain,
                subject_name=subj_name,
                unit_title=u_title,
                topic_title=t_title,
                is_interactive=kwargs.pop("is_interactive", True),
                idempotency_key=idempotency_key,
                output_token_budget=kwargs.pop("max_tokens", 4096) or 4096,
                max_tokens=max_total_tokens,
                max_retries=kwargs.pop("max_retries", 2)
            )
        return await AIExecutionController.execute_text(
            context=context,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            session=session,
            **kwargs
        )

    @classmethod
    async def generate_structured(
        cls,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        task: Optional[EducationalTaskCategory] = None,
        provider_id: Optional[str] = None,
        model_id: Optional[str] = None,
        student_id: Optional[int] = None,
        subject_id: Optional[int] = None,
        idempotency_key: Optional[str] = None,
        session: Optional[Any] = None,
        **kwargs: Any
    ) -> Tuple[T, AIResponseMetadata]:
        if provider_id and model_id:
            resolved_pid, resolved_mid = cls.resolve_provider_and_model(task, provider_id, model_id)
            provider = ProviderRegistry.get(resolved_pid)
            if not provider:
                raise AIUnavailableError(f"Provider '{resolved_pid}' could not be loaded.")
            return await provider.generate_structured(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                model=resolved_mid,
                **kwargs
            )

        import uuid
        from app.services.ai.execution_controller import AIExecutionController
        from app.services.ai.types import AIOperationContext

        existing_context = kwargs.pop("context", None)
        max_total_tokens = kwargs.pop("max_total_tokens", None)
        if max_total_tokens is None:
            max_total_tokens = kwargs.pop("max_operation_tokens", None)
        if existing_context is not None:
            context = existing_context
            if max_total_tokens is not None and context.max_tokens is None:
                context.max_tokens = max_total_tokens
                context.remaining_token_budget = max_total_tokens
        else:
            resolved_task = task or EducationalTaskCategory.NOTES_GENERATION
            subj_name = kwargs.pop("subject_name", None)
            u_title = kwargs.pop("unit_title", None)
            t_title = kwargs.pop("topic_title", None)
            explicit_domain = kwargs.pop("academic_domain", None)
            domain = explicit_domain or cls.infer_academic_domain(subj_name, u_title, t_title)
            context = AIOperationContext(
                operation_id=kwargs.pop("correlation_id", None) or str(uuid.uuid4()),
                student_id=student_id,
                subject_id=subject_id,
                task=resolved_task,
                academic_domain=domain,
                subject_name=subj_name,
                unit_title=u_title,
                topic_title=t_title,
                is_interactive=kwargs.pop("is_interactive", True),
                required_capabilities=["structured_json"],
                idempotency_key=idempotency_key,
                output_token_budget=kwargs.pop("max_tokens", 4096) or 4096,
                max_tokens=max_total_tokens,
                max_retries=kwargs.pop("max_retries", 2)
            )
        return await AIExecutionController.execute_structured(
            context=context,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=response_schema,
            session=session,
            **kwargs
        )
