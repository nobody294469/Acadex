"""Centralized AI Execution Controller with Bounded Automatic Failover and Persistent Accounting.

All application AI requests pass through this controller to guarantee quota reservations,
task context propagation, provider health checks, failover, and persistent provenance.
"""

import time
import uuid
import hashlib
import logging
import threading
from datetime import datetime, timezone, timedelta
from typing import TypeVar, Type, Optional, Tuple, Any, List, Dict
from pydantic import BaseModel
from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import engine
from app.models.ai_usage import AIOperation, AIProviderCall
from app.services.ai.types import (
    AIMode,
    AIProviderID,
    AIOperationContext,
    EducationalTaskCategory,
    AIResponseMetadata,
    AIUsageMetadata,
    ModelQualificationStatus,
)
from app.services.ai.errors import (
    AIError,
    AIUnavailableError,
    ProviderNotConfiguredError,
    AIRateLimitError,
    ProviderUnavailableError,
    EducationalQualificationRequiredError,
    ModelNotPermittedError,
    FreeTierEligibilityError,
    AITimeoutError,
    AINetworkError,
    InvalidStructuredOutputError,
)
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.router import AIRouter

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger("studiy.ai.controller")

_ACTIVE_OP_LOCK = threading.Lock()
_ACTIVE_OPERATION_IDS: set[str] = set()


class AIExecutionController:
    """Authoritative execution controller governing all AI operations."""

    @classmethod
    def _resolve_candidates_with_diagnostics(
        cls,
        context: AIOperationContext,
        session: Optional[Session] = None
    ) -> Tuple[List[Tuple[str, str]], Dict[str, Any]]:
        """Quality-first candidate resolution enforcing domain restrictions, latency suitability,
        dev vs production authorization, free eligibility, health, and quota.
        Returns (eligible_candidates, non_sensitive_diagnostics).
        """
        mode = AIMode(context.execution_mode) if context.execution_mode else AIRouter.get_execution_mode()
        env_tier = AIRouter.get_authorization_environment(mode)

        diagnostics: Dict[str, Any] = {
            "task": context.task.value,
            "academic_domain": context.academic_domain.value,
            "execution_mode": mode.value,
            "authorization_tier": env_tier.value,
            "is_interactive": context.is_interactive,
            "privacy_classification": context.privacy_classification.value,
            "contains_private_source_material": context.contains_private_source_material,
            "candidates_evaluated": [],
            "skipped_reasons": {},
        }

        if mode == AIMode.UNAVAILABLE:
            raise AIUnavailableError(
                "AI generation is currently disabled or unavailable. Previously saved study resources remain accessible."
            )

        if mode == AIMode.MOCK:
            diagnostics["selected_via"] = "mock_mode"
            return [(AIProviderID.MOCK.value, "mock-academic-engine")], diagnostics

        # Explicit task-specific authorization for restricted personal live operation
        RESTRICTED_DEV_AUTHORIZED_TASKS = {
            EducationalTaskCategory.SYLLABUS_EXTRACTION,
            EducationalTaskCategory.SIMPLE_EXPLANATION,
            EducationalTaskCategory.DETAILED_EXPLANATION,
            EducationalTaskCategory.ALTERNATIVE_EXPLANATION,
            EducationalTaskCategory.FOLLOW_UP_LEARNING,
            EducationalTaskCategory.NOTES_GENERATION,
            EducationalTaskCategory.UNDERSTANDING_CHECK_GENERATION,
            EducationalTaskCategory.VISUAL_REVISION_GENERATION,
            EducationalTaskCategory.TARGETED_REVISION,
            EducationalTaskCategory.QUESTION_GENERATION,
            EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
            EducationalTaskCategory.QUESTION_VALIDATION,
            EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
            EducationalTaskCategory.PYQ_EXTRACTION,
            EducationalTaskCategory.PYQ_MAPPING,
            EducationalTaskCategory.PYQ_ANSWER_GENERATION,
        }

        if mode == AIMode.RESTRICTED_DEV_LIVE and context.task not in RESTRICTED_DEV_AUTHORIZED_TASKS:
            raise AIUnavailableError(
                f"Task '{context.task.value}' is not authorized for restricted personal live execution."
            )

        if (
            mode == AIMode.RESTRICTED_DEV_LIVE
            and getattr(settings, "AI_RESTRICTED_LEARN_NOTES_ONLY", False)
            and context.task not in {
                EducationalTaskCategory.DETAILED_EXPLANATION,
                EducationalTaskCategory.SIMPLE_EXPLANATION,
                EducationalTaskCategory.ALTERNATIVE_EXPLANATION,
                EducationalTaskCategory.FOLLOW_UP_LEARNING,
                EducationalTaskCategory.NOTES_GENERATION,
                EducationalTaskCategory.UNDERSTANDING_CHECK_GENERATION,
            }
        ):
            raise AIUnavailableError(
                f"Task '{context.task.value}' is restricted in this initial personal live session. "
                "Only bounded Learn and Notes workflows are currently enabled."
            )

        # LIVE / RESTRICTED_DEV_LIVE MODE
        free_only = getattr(settings, "AI_FREE_ONLY", True)

        if context.preferred_provider and context.preferred_model:
            candidate_priors = [(context.preferred_provider, context.preferred_model)]
        else:
            candidate_priors = AIRouter.get_candidate_chain_for_task(context.task, context.academic_domain)
            existing_providers = {p for p, _ in candidate_priors}
            for pid, m_attr, default_m in [
                (AIProviderID.GEMINI.value, "GEMINI_MODEL", "gemini-2.5-flash"),
                (AIProviderID.GROQ.value, "GROQ_MODEL", "openai/gpt-oss-120b"),
                (AIProviderID.OPENROUTER.value, "OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"),
                (AIProviderID.CLOUDFLARE.value, "CLOUDFLARE_MODEL", "@cf/google/gemma-4-26b-a4b-it"),
            ]:
                cfg_m = getattr(settings, m_attr, default_m)
                if pid not in existing_providers:
                    candidate_priors.append((pid, cfg_m))
                else:
                    # Also allow explicitly TASK_QUALIFIED configured model if different, without duplicating provider if not qualified
                    m_info = ModelRegistry.get(cfg_m)
                    if m_info and m_info.qualification_status == ModelQualificationStatus.TASK_QUALIFIED and (pid, cfg_m) not in candidate_priors:
                        candidate_priors.append((pid, cfg_m))

        eligible = []
        unhealthy_reasons = []
        skipped_reasons = {}

        for pid, mid in candidate_priors:
            diagnostics["candidates_evaluated"].append(f"{pid}:{mid}")

            # 1. Provider enablement and credentials
            provider = ProviderRegistry.get(pid)
            if not provider or not provider.is_configured():
                skipped_reasons[f"{pid}:{mid}"] = "provider_not_configured"
                continue

            is_targeted = (context.preferred_provider == pid)
            if pid == AIProviderID.GEMINI.value and not (getattr(settings, "GEMINI_ENABLED", True) or is_targeted):
                skipped_reasons[f"{pid}:{mid}"] = "provider_disabled"
                continue
            if pid == AIProviderID.GROQ.value and not (getattr(settings, "GROQ_ENABLED", False) or is_targeted):
                skipped_reasons[f"{pid}:{mid}"] = "provider_disabled"
                continue
            if pid == AIProviderID.OPENROUTER.value and not (getattr(settings, "OPENROUTER_ENABLED", False) or is_targeted):
                skipped_reasons[f"{pid}:{mid}"] = "provider_disabled"
                continue
            if pid == AIProviderID.CLOUDFLARE.value and not (getattr(settings, "CLOUDFLARE_ENABLED", False) or is_targeted):
                skipped_reasons[f"{pid}:{mid}"] = "provider_disabled"
                continue

            # 2. Free-only safety check
            model_info = ModelRegistry.get(mid)
            if not model_info:
                skipped_reasons[f"{pid}:{mid}"] = "model_not_registered"
                continue
            if free_only and (not model_info.published_free_tier or model_info.requires_paid_plan):
                skipped_reasons[f"{pid}:{mid}"] = "not_free_tier_eligible"
                continue

            # 3. Quality-first task, domain, latency, capability, and dev/prod authorization check
            elig_ok, elig_reason = ModelRegistry.is_eligible_for_context(mid, context, env_tier)
            if not elig_ok:
                skipped_reasons[f"{pid}:{mid}"] = elig_reason
                continue

            # 4. Health tracker check
            if not AIHealthTracker.is_healthy(pid):
                info = AIHealthTracker.get_info(pid)
                retry_hint = ""
                if info.cooldown_until:
                    rem = max(1, int((info.cooldown_until - datetime.now(timezone.utc)).total_seconds()))
                    retry_hint = f", retry in {rem}s (at {info.cooldown_until.strftime('%H:%M:%S UTC')})"
                elif info.quota_reset_at:
                    retry_hint = f", resets at {info.quota_reset_at.strftime('%H:%M:%S UTC')}"
                kind = "provider rate-limit" if info.status.value == "temporarily_rate_limited" else (
                    "local cooldown" if info.status.value == "cooling_down" else info.status.value
                )
                reason = f"{pid} ({kind}{retry_hint})"
                unhealthy_reasons.append(reason)
                skipped_reasons[f"{pid}:{mid}"] = f"unhealthy: {info.status.value}{retry_hint}"
                continue

            # 5. Quota and rate-limit check
            if session:
                quota_ok, quota_msg = AIQuotaManager.check_provider_quota(
                    session=session,
                    provider_id=pid,
                    model_id=mid,
                    estimated_tokens=context.output_token_budget
                )
                if not quota_ok:
                    unhealthy_reasons.append(quota_msg)
                    skipped_reasons[f"{pid}:{mid}"] = f"quota_exceeded: {quota_msg}"
                    continue

            eligible.append((pid, mid))

        diagnostics["skipped_reasons"] = skipped_reasons

        excluded_only_skipped = any(
            "excluded for independent verification" in reason
            for reason in skipped_reasons.values()
        )
        if not eligible and context.exclude_models and context.task == EducationalTaskCategory.QUESTION_VALIDATION and excluded_only_skipped:
            # When excluding the generator model leaves zero eligible validators (e.g. single-provider
            # mode or secondary validator exhausted/restricted), fall back to independent-prompt
            # validation on the remaining eligible model.
            fallback_ctx = context.model_copy(update={"exclude_models": []})
            fallback_eligible, fallback_diag = cls._resolve_candidates_with_diagnostics(fallback_ctx, session)
            fallback_diag["excluded_model_fallback_single_provider"] = True
            return fallback_eligible, fallback_diag

        if not eligible:
            logger.warning("No eligible live AI candidates: %s", diagnostics)
            if unhealthy_reasons:
                raise AIRateLimitError(
                    f"All eligible live AI providers are currently rate-limited or cooling down: {', '.join(unhealthy_reasons)}."
                )
            raise ProviderNotConfiguredError(
                "No live AI provider is configured and qualified for this task and domain. "
                "Configure GEMINI_API_KEY in your environment, or set AI_MODE=mock for local testing."
            )

        return eligible, diagnostics

    @classmethod
    def _get_eligible_candidates(
        cls,
        context: AIOperationContext,
        session: Optional[Session] = None
    ) -> List[Tuple[str, str]]:
        """Resolves ordered (provider_id, model_id) candidates based on mode, qualification, and health."""
        eligible, _ = cls._resolve_candidates_with_diagnostics(context, session)
        return eligible

    resolve_candidates = _get_eligible_candidates
    get_eligible_candidates = _get_eligible_candidates

    @classmethod
    def get_idempotent_result(
        cls,
        idempotency_key: str,
        session: Session,
        student_id: Optional[int] = None,
        task_category: Optional[str] = None,
        subject_id: Optional[int] = None
    ) -> Optional[AIOperation]:
        """Retrieves existing completed AIOperation with matching idempotency key, scoped to student, task, and subject."""
        stmt = select(AIOperation).where(
            AIOperation.idempotency_key == idempotency_key,
            AIOperation.status == "completed"
        )
        if student_id is not None:
            stmt = stmt.where(AIOperation.student_id == student_id)
        if task_category is not None:
            stmt = stmt.where(AIOperation.task_category == task_category)
        if subject_id is not None:
            stmt = stmt.where(AIOperation.subject_id == subject_id)
        return session.exec(stmt).first()

    @staticmethod
    def _resolve_hosted_candidates(
        session: Session,
        student_id: Optional[int],
        candidates: List[Tuple[str, str]],
    ) -> Tuple[bool, Dict[str, str], List[Tuple[str, str]]]:
        """Enforces hosted_beta BYOK isolation and admin shared_ai_enabled gate."""
        is_hosted = (getattr(settings, "DEPLOYMENT_MODE", "personal_local") or "personal_local").strip().lower() == "hosted_beta"
        student_byok: Dict[str, str] = {}
        if not is_hosted:
            return False, student_byok, candidates

        from app.models.hosted import HostedRuntimeConfig
        from app.services.byok_service import get_student_byok_map

        if student_id:
            student_byok = get_student_byok_map(session, student_id)
        rt = session.get(HostedRuntimeConfig, 1)
        shared_ok = rt.shared_ai_enabled if rt is not None else getattr(settings, "HOSTED_SHARED_AI_ENABLED", False)
        if student_byok:
            filtered = [(p, m) for p, m in candidates if p in student_byok]
            if not filtered:
                raise AIUnavailableError(
                    "None of your configured BYOK API keys match an eligible model for this task."
                )
            return True, student_byok, filtered
        if not shared_ok:
            raise AIUnavailableError(
                "Shared hosted AI is currently disabled. Add your own free-tier API key in Settings or contact the administrator."
            )
        return True, student_byok, candidates

    @classmethod
    async def execute_structured(
        cls,
        context: AIOperationContext,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        session: Optional[Session] = None,
        **kwargs: Any
    ) -> Tuple[T, AIResponseMetadata]:
        """Executes a structured generation request with atomic quota reservation, failover, and accounting."""
        own_session = False
        if session is None:
            session = Session(engine)
            own_session = True

        operation: Optional[AIOperation] = None
        total_calls = 0
        try:
            # 1. Idempotency Check: scoped to student, task, subject, and idempotency key
            req_fingerprint = hashlib.sha256(f"{system_prompt}\n---\n{user_prompt}".encode("utf-8")).hexdigest()[:16]

            if context.idempotency_key:
                now_check = datetime.now(timezone.utc)
                # Check for concurrent in-progress duplicate
                in_prog_stmt = select(AIOperation).where(
                    AIOperation.idempotency_key == context.idempotency_key,
                    AIOperation.status == "in_progress",
                )
                if context.student_id is not None:
                    in_prog_stmt = in_prog_stmt.where(AIOperation.student_id == context.student_id)
                if context.task:
                    in_prog_stmt = in_prog_stmt.where(AIOperation.task_category == context.task.value)

                in_progress_ops = session.exec(in_prog_stmt).all()
                lease_cutoff = now_check - timedelta(minutes=5)
                with _ACTIVE_OP_LOCK:
                    active_ids = set(_ACTIVE_OPERATION_IDS)
                for in_progress_op in in_progress_ops:
                    if in_progress_op.operation_id != context.operation_id and (
                        in_progress_op.operation_id in active_ids
                        or (in_progress_op.created_at and in_progress_op.created_at.replace(tzinfo=timezone.utc) >= lease_cutoff)
                    ):
                        raise AIRateLimitError("A concurrent generation request with this idempotency key is already in progress.")

                stmt = select(AIOperation).where(
                    AIOperation.idempotency_key == context.idempotency_key,
                    AIOperation.status == "completed"
                )
                if context.student_id is not None:
                    stmt = stmt.where(AIOperation.student_id == context.student_id)
                if context.task:
                    stmt = stmt.where(AIOperation.task_category == context.task.value)
                if context.subject_id is not None:
                    stmt = stmt.where(AIOperation.subject_id == context.subject_id)

                existing_op = session.exec(stmt).first()
                if existing_op and existing_op.final_outcome:
                    cached_call = session.exec(
                        select(AIProviderCall)
                        .where(
                            AIProviderCall.operation_id == existing_op.operation_id,
                            AIProviderCall.status == "success"
                        )
                    ).first()

                    # Verify request fingerprint compatibility
                    if cached_call and cached_call.provider_request_id and cached_call.provider_request_id != req_fingerprint:
                        raise ValueError(f"Idempotency key '{context.idempotency_key}' collision with incompatible request content.")

                    try:
                        cached_obj = response_schema.model_validate_json(existing_op.final_outcome)
                        orig_provider = cached_call.provider_id if cached_call else "cached"
                        orig_model = (cached_call.actual_model or cached_call.requested_model) if cached_call else "idempotent-cache"

                        cached_meta = AIResponseMetadata(
                            provider_id="cached",
                            model_id=f"cached:{orig_provider}/{orig_model}",
                            execution_mode=existing_op.execution_mode,
                            correlation_id=existing_op.operation_id,
                            usage=AIUsageMetadata(total_tokens=existing_op.total_tokens),
                            structured_validation_passed=True,
                            latency_ms=0.0,
                            provenance="cached",
                            is_cached=True,
                            cached_at=datetime.now(timezone.utc),
                            original_provider_id=orig_provider,
                            original_model_id=orig_model,
                            original_created_at=existing_op.created_at,
                        )
                        return cached_obj, cached_meta
                    except Exception:
                        pass  # Regenerate if cached payload cannot deserialize

            # 2. Student Quota Pre-flight
            quota_ok, quota_msg = AIQuotaManager.check_student_quota(
                session=session,
                student_id=context.student_id,
                estimated_tokens=context.output_token_budget
            )
            if not quota_ok:
                raise AIRateLimitError(quota_msg)

            # 2.5. Composite operation budget pre-flight (fail fast before provider routing/health)
            can_call_ok, can_call_msg = context.can_call()
            if not can_call_ok:
                raise AIRateLimitError(can_call_msg)

            # 3. Resolve Eligible Candidates BEFORE creating an in_progress operation
            # 2.5. Composite operation budget pre-flight
            can_call_ok, can_call_msg = context.can_call()
            if not can_call_ok:
                raise AIRateLimitError(can_call_msg)

            candidates, routing_diagnostics = cls._resolve_candidates_with_diagnostics(context, session)

            # 4. Create Persistent Operation
            now = datetime.now(timezone.utc)
            mode = AIMode(context.execution_mode) if context.execution_mode else AIRouter.get_execution_mode()
            operation = AIOperation(
                operation_id=context.operation_id,
                idempotency_key=context.idempotency_key,
                student_id=context.student_id,
                subject_id=context.subject_id,
                task_category=context.task.value,
                execution_mode=mode.value,
                status="in_progress",
                token_budget=context.output_token_budget,
                created_at=now,
            )
            session.add(operation)
            session.commit()
            session.refresh(operation)
            with _ACTIVE_OP_LOCK:
                _ACTIVE_OPERATION_IDS.add(context.operation_id)

            last_error: Optional[Exception] = None
            profile = (getattr(settings, "AI_OPERATING_PROFILE", "safe_mock") or "safe_mock").strip().lower()
            if context.preferred_provider:
                max_calls = 1
            elif mode == AIMode.RESTRICTED_DEV_LIVE and profile == "restricted_multi_provider_live":
                # Allow 1 primary + at most 1 alternate-provider fallback (distinct from same-provider retries=0)
                max_calls = 2
                if context.remaining_retries is not None and context.remaining_retries < 1:
                    context.remaining_retries = 1
            else:
                max_calls = min(context.max_retries + 1, 5)

            schema_overhead = min(256, len(str(response_schema.model_json_schema())) // 16)
            est_input_tokens = (len(system_prompt) + len(user_prompt)) // 3 + 64 + schema_overhead
            base_est_total_tokens = est_input_tokens + context.output_token_budget

            is_hosted, student_byok, candidates = cls._resolve_hosted_candidates(
                session, context.student_id, candidates
            )

            # 5. Bounded Provider Execution Loop
            for provider_id, model_id in candidates:
                if total_calls >= max_calls:
                    break

                can_call_ok, can_call_msg = context.can_call()
                if not can_call_ok:
                    logger.warning("Composite budget check halted op=%s: %s", context.operation_id, can_call_msg)
                    break

                model_info = ModelRegistry.get(model_id)
                if model_info and model_info.supports_reasoning:
                    reasoning_margin = (
                        max(256, min(1024, context.output_token_budget // 2))
                        if provider_id == "groq"
                        else min(256, max(64, context.output_token_budget // 4))
                    )
                else:
                    reasoning_margin = 64
                est_total_tokens = base_est_total_tokens + reasoning_margin

                if context.max_tokens is not None and (context.tokens_consumed + est_total_tokens) > context.max_tokens:
                    logger.warning(
                        "Hard token budget check halted op=%s: projected (%s + %s) > max_tokens (%s)",
                        context.operation_id, context.tokens_consumed, est_total_tokens, context.max_tokens
                    )
                    last_error = AIRateLimitError(
                        f"Hard operation token budget would be exceeded ({context.tokens_consumed} + {est_total_tokens} > {context.max_tokens})."
                    )
                    break

                provider = ProviderRegistry.get(provider_id)
                if not provider:
                    continue
                if is_hosted and provider_id in student_byok:
                    provider = provider.__class__(api_key=student_byok[provider_id])

                # Atomic Quota Reservation (exclude this operation's own in_progress row)
                try:
                    reservation = AIQuotaManager.reserve_quota(
                        session=session,
                        student_id=context.student_id,
                        provider_id=provider_id,
                        model_id=model_id,
                        task_category=context.task.value,
                        estimated_tokens=est_total_tokens,
                        exclude_operation_id=context.operation_id,
                    )
                except AIRateLimitError as rle:
                    logger.warning(
                        "Quota reservation rejected for provider %s in op %s: %s. Attempting failover.",
                        provider_id, context.operation_id, rle
                    )
                    last_error = rle
                    continue

                total_calls += 1

                call_record = AIProviderCall(
                    operation_id=context.operation_id,
                    provider_id=provider_id,
                    requested_model=model_id,
                    attempt_number=total_calls,
                    status="in_progress",
                    provider_request_id=req_fingerprint,
                    created_at=datetime.now(timezone.utc),
                )
                session.add(call_record)
                session.commit()
                session.refresh(call_record)

                try:
                    t0 = time.perf_counter()
                    provider_kwargs = dict(kwargs)
                    timeout_secs = provider_kwargs.pop("timeout_seconds", getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 30.0))
                    if model_info and model_info.is_slow_async_only:
                        timeout_secs = max(float(timeout_secs), 90.0)
                    default_max_tok = context.output_token_budget
                    if provider_id == AIProviderID.OPENROUTER.value and model_info and model_info.supports_reasoning:
                        bounded_floor = 2500
                        if context.max_tokens is not None:
                            bounded_floor = min(bounded_floor, max(context.output_token_budget, context.max_tokens - context.tokens_consumed))
                        default_max_tok = max(default_max_tok, bounded_floor)
                    provider_kwargs.setdefault("max_tokens", default_max_tok)
                    provider_kwargs.setdefault("max_output_tokens", default_max_tok)
                    result, meta = await provider.generate_structured(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        response_schema=response_schema,
                        model=model_id,
                        correlation_id=context.operation_id,
                        timeout_seconds=timeout_secs,
                        max_retries=context.max_retries,
                        **provider_kwargs
                    )
                    latency = (time.perf_counter() - t0) * 1000

                    # Successful response: reconcile quota and record metrics
                    actual_tokens = meta.usage.total_tokens or context.output_token_budget
                    context.tokens_consumed += actual_tokens
                    context.record_call_consumption(actual_tokens)
                    if context.max_tokens is not None and context.tokens_consumed > context.max_tokens:
                        logger.warning(
                            "Hard operation token budget exceeded post-call op=%s: %s > %s",
                            context.operation_id, context.tokens_consumed, context.max_tokens,
                        )
                        routing_diagnostics["budget_violation"] = True
                        context.remaining_token_budget = 0
                    AIQuotaManager.reconcile_reservation(session, reservation.reservation_id, actual_tokens)
                    AIHealthTracker.record_success(provider_id)

                    call_record.status = "success"
                    call_record.actual_model = meta.model_id
                    call_record.input_tokens = meta.usage.input_tokens
                    call_record.output_tokens = meta.usage.output_tokens
                    call_record.total_tokens = meta.usage.total_tokens
                    call_record.latency_ms = latency
                    session.add(call_record)

                    operation.status = "completed"
                    operation.actual_calls_count = total_calls
                    operation.total_input_tokens = meta.usage.input_tokens or 0
                    operation.total_output_tokens = meta.usage.output_tokens or 0
                    operation.total_tokens = meta.usage.total_tokens or 0
                    if meta.usage.total_tokens is None:
                        operation.unknown_tokens_count = 1
                    operation.total_latency_ms = latency
                    operation.completed_at = datetime.now(timezone.utc)
                    if hasattr(result, "model_dump_json"):
                        operation.final_outcome = result.model_dump_json()
                    session.add(operation)
                    session.commit()

                    routing_diagnostics["selected_provider"] = provider_id
                    routing_diagnostics["selected_model"] = meta.model_id or model_id
                    meta.academic_domain = context.academic_domain.value
                    meta.routing_diagnostics = routing_diagnostics
                    meta.contributing_providers = [f"{provider_id}:{meta.model_id or model_id}"]

                    return result, meta

                except Exception as exc:
                    latency = (time.perf_counter() - t0) * 1000
                    last_error = exc
                    context.calls_made += 1
                    if context.remaining_retries is not None:
                        context.remaining_retries -= 1

                    exc_usage = getattr(exc, "usage", None)
                    exc_total = getattr(exc_usage, "total_tokens", None) if exc_usage is not None else None
                    exc_in = getattr(exc_usage, "input_tokens", None) if exc_usage is not None else None
                    exc_out = getattr(exc_usage, "output_tokens", None) if exc_usage is not None else None
                    if exc_total is None and (exc_in is not None or exc_out is not None):
                        exc_total = (exc_in or 0) + (exc_out or 0)

                    is_uncertain = isinstance(
                        exc,
                        (AITimeoutError, AINetworkError, InvalidStructuredOutputError, ProviderUnavailableError),
                    ) or any(
                        w in str(exc).lower() for w in ["timeout", "timed out", "deadline", "connection", "reset"]
                    )
                    if exc_total is not None and exc_total > 0:
                        context.tokens_consumed += exc_total
                        context.record_call_consumption(exc_total)
                        if context.max_tokens is not None and context.tokens_consumed > context.max_tokens:
                            routing_diagnostics["budget_violation"] = True
                            context.remaining_token_budget = 0
                        AIQuotaManager.reconcile_reservation(session, reservation.reservation_id, exc_total)
                        call_record.input_tokens = exc_in
                        call_record.output_tokens = exc_out
                        call_record.total_tokens = exc_total
                        operation.total_input_tokens = (operation.total_input_tokens or 0) + (exc_in or 0)
                        operation.total_output_tokens = (operation.total_output_tokens or 0) + (exc_out or 0)
                        operation.total_tokens = (operation.total_tokens or 0) + exc_total
                    elif is_uncertain:
                        AIQuotaManager.record_uncertain_consumption(
                            session, reservation.reservation_id, est_total_tokens
                        )
                        operation.unknown_tokens_count = (operation.unknown_tokens_count or 0) + 1
                    else:
                        AIQuotaManager.release_reservation(session, reservation.reservation_id)

                    AIHealthTracker.record_failure(provider_id, exc)

                    call_record.status = "failed"
                    call_record.error_category = type(exc).__name__
                    call_record.retry_reason = str(exc)
                    call_record.latency_ms = latency
                    operation.total_latency_ms = (operation.total_latency_ms or 0.0) + latency
                    session.add(call_record)
                    session.commit()

                    logger.warning(
                        "Provider call failed for op=%s provider=%s: %s. Attempting failover.",
                        context.operation_id, provider_id, str(exc)
                    )
                    # Proceed to next eligible candidate in bounded loop
                    continue

            # If all candidate attempts failed
            operation.status = "failed"
            operation.actual_calls_count = total_calls
            operation.error_message = str(last_error) if last_error else "All candidate providers failed."
            operation.completed_at = datetime.now(timezone.utc)
            session.add(operation)
            session.commit()

            raise last_error or AIUnavailableError("Failed to generate content across all eligible providers.")

        except Exception as outer_exc:
            if operation is not None and operation.status == "in_progress":
                operation.status = "failed"
                operation.actual_calls_count = total_calls
                operation.error_message = str(outer_exc)
                operation.completed_at = datetime.now(timezone.utc)
                session.add(operation)
                session.commit()
            raise

        finally:
            with _ACTIVE_OP_LOCK:
                _ACTIVE_OPERATION_IDS.discard(context.operation_id)
            if own_session:
                session.close()

    @classmethod
    async def execute_text(
        cls,
        context: AIOperationContext,
        system_prompt: str,
        user_prompt: str,
        session: Optional[Session] = None,
        **kwargs: Any
    ) -> Tuple[str, AIResponseMetadata]:
        """Executes a plain text generation request through the controller."""
        own_session = False
        if session is None:
            session = Session(engine)
            own_session = True

        operation: Optional[AIOperation] = None
        total_calls = 0
        try:
            # 1. Idempotency Check: scoped to student, task, subject, and idempotency key
            req_fingerprint = hashlib.sha256(f"{system_prompt}\n---\n{user_prompt}".encode("utf-8")).hexdigest()[:16]

            if context.idempotency_key:
                now_check = datetime.now(timezone.utc)
                in_prog_stmt = select(AIOperation).where(
                    AIOperation.idempotency_key == context.idempotency_key,
                    AIOperation.status == "in_progress",
                )
                if context.student_id is not None:
                    in_prog_stmt = in_prog_stmt.where(AIOperation.student_id == context.student_id)
                if context.task:
                    in_prog_stmt = in_prog_stmt.where(AIOperation.task_category == context.task.value)

                in_progress_ops = session.exec(in_prog_stmt).all()
                lease_cutoff = now_check - timedelta(minutes=5)
                with _ACTIVE_OP_LOCK:
                    active_ids = set(_ACTIVE_OPERATION_IDS)
                for in_progress_op in in_progress_ops:
                    if in_progress_op.operation_id != context.operation_id and (
                        in_progress_op.operation_id in active_ids
                        or (in_progress_op.created_at and in_progress_op.created_at.replace(tzinfo=timezone.utc) >= lease_cutoff)
                    ):
                        raise AIRateLimitError("A concurrent generation request with this idempotency key is already in progress.")

                stmt = select(AIOperation).where(
                    AIOperation.idempotency_key == context.idempotency_key,
                    AIOperation.status == "completed"
                )
                if context.student_id is not None:
                    stmt = stmt.where(AIOperation.student_id == context.student_id)
                if context.task:
                    stmt = stmt.where(AIOperation.task_category == context.task.value)
                if context.subject_id is not None:
                    stmt = stmt.where(AIOperation.subject_id == context.subject_id)

                existing_op = session.exec(stmt).first()
                if existing_op and existing_op.final_outcome:
                    cached_call = session.exec(
                        select(AIProviderCall)
                        .where(
                            AIProviderCall.operation_id == existing_op.operation_id,
                            AIProviderCall.status == "success"
                        )
                    ).first()

                    if cached_call and cached_call.provider_request_id and cached_call.provider_request_id != req_fingerprint:
                        raise ValueError(f"Idempotency key '{context.idempotency_key}' collision with incompatible request content.")

                    orig_p = cached_call.provider_id if cached_call else "cached"
                    orig_m = (cached_call.actual_model or cached_call.requested_model) if cached_call else "idempotent-cache"

                    cached_meta = AIResponseMetadata(
                        provider_id="cached",
                        model_id=f"cached:{orig_p}/{orig_m}",
                        execution_mode=existing_op.execution_mode,
                        correlation_id=existing_op.operation_id,
                        usage=AIUsageMetadata(total_tokens=existing_op.total_tokens),
                        structured_validation_passed=True,
                        latency_ms=0.0,
                        provenance="cached",
                        is_cached=True,
                        cached_at=datetime.now(timezone.utc),
                        original_provider_id=orig_p,
                        original_model_id=orig_m,
                        original_created_at=existing_op.created_at,
                    )
                    return existing_op.final_outcome, cached_meta

            # 2. Student Quota Pre-flight
            quota_ok, quota_msg = AIQuotaManager.check_student_quota(
                session=session,
                student_id=context.student_id,
                estimated_tokens=context.output_token_budget
            )
            if not quota_ok:
                raise AIRateLimitError(quota_msg)

            # 2.5. Composite operation budget pre-flight
            can_call_ok, can_call_msg = context.can_call()
            if not can_call_ok:
                raise AIRateLimitError(can_call_msg)

            candidates, routing_diagnostics = cls._resolve_candidates_with_diagnostics(context, session)

            now = datetime.now(timezone.utc)
            mode = AIMode(context.execution_mode) if context.execution_mode else AIRouter.get_execution_mode()
            operation = AIOperation(
                operation_id=context.operation_id,
                idempotency_key=context.idempotency_key,
                student_id=context.student_id,
                subject_id=context.subject_id,
                task_category=context.task.value,
                execution_mode=mode.value,
                status="in_progress",
                token_budget=context.output_token_budget,
                created_at=now,
            )
            session.add(operation)
            session.commit()
            session.refresh(operation)
            with _ACTIVE_OP_LOCK:
                _ACTIVE_OPERATION_IDS.add(context.operation_id)

            last_error: Optional[Exception] = None
            profile = (getattr(settings, "AI_OPERATING_PROFILE", "safe_mock") or "safe_mock").strip().lower()
            if context.preferred_provider:
                max_calls = 1
            elif mode == AIMode.RESTRICTED_DEV_LIVE and profile == "restricted_multi_provider_live":
                # Allow 1 primary + at most 1 alternate-provider fallback (distinct from same-provider retries=0)
                max_calls = 2
                if context.remaining_retries is not None and context.remaining_retries < 1:
                    context.remaining_retries = 1
            else:
                max_calls = min(context.max_retries + 1, 5)

            est_input_tokens = (len(system_prompt) + len(user_prompt)) // 3 + 64
            base_est_total_tokens = est_input_tokens + context.output_token_budget
            is_hosted, student_byok, candidates = cls._resolve_hosted_candidates(
                session, context.student_id, candidates
            )

            for provider_id, model_id in candidates:
                if total_calls >= max_calls:
                    break

                can_call_ok, can_call_msg = context.can_call()
                if not can_call_ok:
                    logger.warning("Composite budget check halted op=%s: %s", context.operation_id, can_call_msg)
                    break

                model_info = ModelRegistry.get(model_id)
                if model_info and model_info.supports_reasoning:
                    reasoning_margin = (
                        max(256, min(1024, context.output_token_budget // 2))
                        if provider_id == "groq"
                        else min(256, max(64, context.output_token_budget // 4))
                    )
                else:
                    reasoning_margin = 64
                est_total_tokens = base_est_total_tokens + reasoning_margin

                if context.max_tokens is not None and (context.tokens_consumed + est_total_tokens) > context.max_tokens:
                    logger.warning(
                        "Hard token budget check halted op=%s: projected (%s + %s) > max_tokens (%s)",
                        context.operation_id, context.tokens_consumed, est_total_tokens, context.max_tokens
                    )
                    last_error = AIRateLimitError(
                        f"Hard operation token budget would be exceeded ({context.tokens_consumed} + {est_total_tokens} > {context.max_tokens})."
                    )
                    break

                provider = ProviderRegistry.get(provider_id)
                if not provider:
                    continue
                if is_hosted and provider_id in student_byok:
                    provider = provider.__class__(api_key=student_byok[provider_id])

                try:
                    reservation = AIQuotaManager.reserve_quota(
                        session=session,
                        student_id=context.student_id,
                        provider_id=provider_id,
                        model_id=model_id,
                        task_category=context.task.value,
                        estimated_tokens=est_total_tokens,
                        exclude_operation_id=context.operation_id,
                    )
                except AIRateLimitError as rle:
                    logger.warning(
                        "Quota reservation rejected for provider %s in op %s: %s. Attempting failover.",
                        provider_id, context.operation_id, rle
                    )
                    last_error = rle
                    continue

                total_calls += 1

                call_record = AIProviderCall(
                    operation_id=context.operation_id,
                    provider_id=provider_id,
                    requested_model=model_id,
                    attempt_number=total_calls,
                    status="in_progress",
                    provider_request_id=req_fingerprint,
                    created_at=datetime.now(timezone.utc),
                )
                session.add(call_record)
                session.commit()
                session.refresh(call_record)

                try:
                    t0 = time.perf_counter()
                    provider_kwargs = dict(kwargs)
                    timeout_secs = provider_kwargs.pop("timeout_seconds", getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 30.0))
                    text, meta = await provider.generate_text(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        model=model_id,
                        correlation_id=context.operation_id,
                        timeout_seconds=timeout_secs,
                        max_retries=context.max_retries,
                        **provider_kwargs
                    )
                    latency = (time.perf_counter() - t0) * 1000

                    actual_tokens = meta.usage.total_tokens or context.output_token_budget
                    context.record_call_consumption(actual_tokens)
                    AIQuotaManager.reconcile_reservation(session, reservation.reservation_id, actual_tokens)
                    AIHealthTracker.record_success(provider_id)

                    call_record.status = "success"
                    call_record.actual_model = meta.model_id
                    call_record.input_tokens = meta.usage.input_tokens
                    call_record.output_tokens = meta.usage.output_tokens
                    call_record.total_tokens = meta.usage.total_tokens
                    call_record.latency_ms = latency
                    session.add(call_record)

                    operation.status = "completed"
                    operation.actual_calls_count = total_calls
                    operation.total_tokens = meta.usage.total_tokens or 0
                    operation.total_latency_ms = latency
                    operation.completed_at = datetime.now(timezone.utc)
                    operation.final_outcome = text[:500]
                    session.add(operation)
                    session.commit()

                    routing_diagnostics["selected_provider"] = provider_id
                    routing_diagnostics["selected_model"] = meta.model_id or model_id
                    meta.academic_domain = context.academic_domain.value
                    meta.routing_diagnostics = routing_diagnostics
                    meta.contributing_providers = [f"{provider_id}:{meta.model_id or model_id}"]

                    return text, meta
                except Exception as exc:
                    latency = (time.perf_counter() - t0) * 1000
                    last_error = exc
                    context.calls_made += 1
                    if context.remaining_retries is not None:
                        context.remaining_retries -= 1

                    exc_usage = getattr(exc, "usage", None)
                    exc_total = getattr(exc_usage, "total_tokens", None) if exc_usage is not None else None
                    exc_in = getattr(exc_usage, "input_tokens", None) if exc_usage is not None else None
                    exc_out = getattr(exc_usage, "output_tokens", None) if exc_usage is not None else None
                    if exc_total is None and (exc_in is not None or exc_out is not None):
                        exc_total = (exc_in or 0) + (exc_out or 0)

                    is_uncertain = isinstance(
                        exc,
                        (AITimeoutError, AINetworkError, InvalidStructuredOutputError, ProviderUnavailableError),
                    ) or any(
                        w in str(exc).lower() for w in ["timeout", "timed out", "deadline", "connection", "reset"]
                    )
                    if exc_total is not None and exc_total > 0:
                        context.tokens_consumed += exc_total
                        context.record_call_consumption(exc_total)
                        if context.max_tokens is not None and context.tokens_consumed > context.max_tokens:
                            routing_diagnostics["budget_violation"] = True
                            context.remaining_token_budget = 0
                        AIQuotaManager.reconcile_reservation(session, reservation.reservation_id, exc_total)
                        call_record.input_tokens = exc_in
                        call_record.output_tokens = exc_out
                        call_record.total_tokens = exc_total
                        operation.total_input_tokens = (operation.total_input_tokens or 0) + (exc_in or 0)
                        operation.total_output_tokens = (operation.total_output_tokens or 0) + (exc_out or 0)
                        operation.total_tokens = (operation.total_tokens or 0) + exc_total
                    elif is_uncertain:
                        AIQuotaManager.record_uncertain_consumption(
                            session, reservation.reservation_id, est_total_tokens
                        )
                        operation.unknown_tokens_count = (operation.unknown_tokens_count or 0) + 1
                    else:
                        AIQuotaManager.release_reservation(session, reservation.reservation_id)

                    AIHealthTracker.record_failure(provider_id, exc)

                    call_record.status = "failed"
                    call_record.error_category = type(exc).__name__
                    call_record.retry_reason = str(exc)
                    call_record.latency_ms = latency
                    operation.total_latency_ms = (operation.total_latency_ms or 0.0) + latency
                    session.add(call_record)
                    session.commit()
                    continue

            operation.status = "failed"
            operation.actual_calls_count = total_calls
            operation.error_message = str(last_error) if last_error else "Failed text generation"
            operation.completed_at = datetime.now(timezone.utc)
            session.add(operation)
            session.commit()
            raise last_error or AIUnavailableError("Failed to generate text across all eligible providers.")

        except Exception as outer_exc:
            if operation is not None and operation.status == "in_progress":
                operation.status = "failed"
                operation.actual_calls_count = total_calls
                operation.error_message = str(outer_exc)
                operation.completed_at = datetime.now(timezone.utc)
                session.add(operation)
                session.commit()
            raise

        finally:
            with _ACTIVE_OP_LOCK:
                _ACTIVE_OPERATION_IDS.discard(context.operation_id)
            if own_session:
                session.close()
