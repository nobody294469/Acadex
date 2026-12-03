"""Phase 12B.1 offline tests for multi-provider quota infrastructure,
Cloudflare Workers AI adapter, neuron accounting, privacy-aware routing,
unified usage summary reporting, and fail-closed free-only safeguards.
"""

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from pydantic import BaseModel
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall, AIQuotaReservation
from app.models.student import Student
from app.services.ai.errors import FreeTierEligibilityError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.cloudflare_provider import CloudflareProvider
from app.services.ai.providers.openrouter_provider import OpenRouterProvider
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.types import (
    AIProviderID,
    AIOperationContext,
    AcademicDomain,
    AuthorizationEnvironment,
    EducationalTaskCategory,
    PrivacyClassification,
)


class _SampleSchema(BaseModel):
    answer: str


@pytest.fixture
def mem_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Student(id=1, full_name="Test Student", email="test@example.com", hashed_password="x"))
        session.commit()
        yield session


def test_unified_usage_summary_matches_effective_limits_and_dispatch_accounting(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 12)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 35)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 80000)

    now = datetime.now(timezone.utc)
    # 1 completed live op (counted)
    mem_session.add(AIOperation(
        operation_id="op-live-1", student_id=1, task_category="notes_generation",
        execution_mode="restricted_dev_live", status="completed",
        actual_calls_count=1, total_tokens=1200, created_at=now,
    ))
    # 1 pre-dispatch failure (NOT counted)
    mem_session.add(AIOperation(
        operation_id="op-predisp-fail", student_id=1, task_category="notes_generation",
        execution_mode="restricted_dev_live", status="failed",
        actual_calls_count=0, unknown_tokens_count=0, total_tokens=0, created_at=now,
    ))
    # 1 mock op (NOT counted in live mode)
    mem_session.add(AIOperation(
        operation_id="op-mock-1", student_id=1, task_category="notes_generation",
        execution_mode="mock", status="completed",
        actual_calls_count=1, total_tokens=500, created_at=now,
    ))
    mem_session.commit()

    snap = AIQuotaManager.get_student_quota_snapshot(mem_session, 1)
    summary = AIQuotaManager.get_student_usage_summary(mem_session, 1)

    assert summary["hourly_operations_limit"] == snap["hourly_limit"] == 12
    assert summary["daily_operations_limit"] == snap["daily_ops_limit"] == 35
    assert summary["daily_tokens_limit"] == snap["daily_token_limit"] == 80000
    assert summary["hourly_operations_used"] == snap["hourly_used"] == 1
    assert summary["daily_operations_used"] == snap["daily_ops_used"] == 1
    assert summary["daily_tokens_used"] == snap["daily_tokens_used"] == 1200


def test_account_level_provider_quota_shared_across_students(mem_session: Session):
    now = datetime.now(timezone.utc)
    # Two different students share the same OpenRouter credential pool (50 RPD at $0)
    for i in range(50):
        mem_session.add(AIProviderCall(
            operation_id=f"op-s{i % 2}-{i}",
            provider_id="openrouter",
            requested_model="nvidia/nemotron-3-ultra-550b-a55b:free",
            status="success",
            total_tokens=100,
            created_at=now - timedelta(minutes=10),
        ))
    mem_session.commit()

    ok, msg = AIQuotaManager.check_provider_quota(
        mem_session, "openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free", estimated_tokens=500
    )
    assert not ok
    assert "50/50 RPD" in msg


def test_provider_quota_exhaustion_is_independent_across_providers(mem_session: Session):
    now = datetime.now(timezone.utc)
    # Exhaust Groq TPM (8,000 TPM)
    mem_session.add(AIProviderCall(
        operation_id="op-groq-heavy",
        provider_id="groq",
        requested_model="openai/gpt-oss-120b",
        status="success",
        total_tokens=7500,
        created_at=now,
    ))
    mem_session.commit()

    groq_ok, _ = AIQuotaManager.check_provider_quota(mem_session, "groq", "openai/gpt-oss-120b", estimated_tokens=1000)
    gemini_ok, _ = AIQuotaManager.check_provider_quota(mem_session, "gemini", "gemini-3.5-flash-lite", estimated_tokens=1000)
    cf_ok, _ = AIQuotaManager.check_provider_quota(mem_session, "cloudflare", "@cf/google/gemma-4-26b-a4b-it", estimated_tokens=1000)

    assert not groq_ok
    assert gemini_ok
    assert cf_ok


def test_cloudflare_neuron_estimation_and_utc_reset(mem_session: Session):
    # Neurons are distinct from tokens: 20/1K input + 60/1K output for gemma-4-26b
    est = CloudflareProvider.estimate_neurons("@cf/google/gemma-4-26b-a4b-it", 1000, 1000)
    assert est == 80.0

    now = datetime.now(timezone.utc)
    yesterday = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=1)
    # Yesterday's calls before 00:00 UTC should be reset
    mem_session.add(AIProviderCall(
        operation_id="cf-old",
        provider_id="cloudflare",
        requested_model="@cf/google/gemma-4-26b-a4b-it",
        status="success",
        input_tokens=100000,
        output_tokens=200000,
        total_tokens=300000,
        created_at=yesterday,
    ))
    mem_session.commit()

    ok_after_reset, _ = AIQuotaManager.check_provider_quota(
        mem_session, "cloudflare", "@cf/google/gemma-4-26b-a4b-it", estimated_tokens=1000
    )
    assert ok_after_reset

    # Today's usage exceeding 10,000 Neurons/day blocks further calls
    mem_session.add(AIProviderCall(
        operation_id="cf-today",
        provider_id="cloudflare",
        requested_model="@cf/google/gemma-4-26b-a4b-it",
        status="success",
        input_tokens=50000,
        output_tokens=150000,  # 1,000 + 9,000 = 10,000 neurons
        total_tokens=200000,
        created_at=now,
    ))
    mem_session.commit()

    ok_exhausted, msg = AIQuotaManager.check_provider_quota(
        mem_session, "cloudflare", "@cf/google/gemma-4-26b-a4b-it", estimated_tokens=1000
    )
    assert not ok_exhausted
    assert "Neurons budget reached" in msg


def test_cloudflare_fail_closed_workers_paid_rejection(monkeypatch):
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    cf = CloudflareProvider(account_id="acc123", api_token="tok123")

    with pytest.raises(FreeTierEligibilityError):
        cf._validate_model_request("@cf/zai-org/glm-5.2")

    # HTTP 403 with error 5035 normalizes to FreeTierEligibilityError
    req = httpx.Request("POST", "https://api.cloudflare.com/client/v4/accounts/acc123/ai/v1/chat/completions")
    resp = httpx.Response(403, request=req, text='{"errors":[{"code":5035,"message":"Requires Workers Paid"}]}')
    norm = cf._normalize_http_error(httpx.HTTPStatusError("403", request=req, response=resp), "@cf/google/gemma-4-26b-a4b-it")
    assert isinstance(norm, FreeTierEligibilityError)

    # OpenRouter non-:free also rejected
    or_prov = OpenRouterProvider(api_key="or-key")
    with pytest.raises(FreeTierEligibilityError):
        or_prov._validate_model_request("openai/gpt-4o")


@pytest.mark.anyio
async def test_cloudflare_mocked_http_and_rate_limit_headers(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    cf = CloudflareProvider(account_id="acc123", api_token="tok123")

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.headers = {
        "x-ratelimit-remaining-requests": "42",
        "x-ratelimit-remaining-tokens": "9000",
    }
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": json.dumps({"answer": "42"})}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 500, "completion_tokens": 250, "total_tokens": 750},
    }

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.post = AsyncMock(return_value=mock_resp)

    with patch("app.services.ai.providers.openai_compatible.httpx.AsyncClient", return_value=mock_client):
        parsed, meta = await cf.generate_structured(
            system_prompt="Return JSON",
            user_prompt="What is 6*7?",
            response_schema=_SampleSchema,
            model="@cf/google/gemma-4-26b-a4b-it",
        )

    assert parsed.answer == "42"
    assert meta.usage.compute_unit_name == "neurons"
    assert meta.usage.compute_units == 25.0  # (0.5*20) + (0.25*60) = 10 + 15 = 25

    hdrs = AIQuotaManager.get_provider_rate_limit_headers("cloudflare")
    assert hdrs is not None
    assert hdrs["remaining_requests"] == "42"
    assert hdrs["remaining_tokens"] == "9000"


def test_privacy_aware_routing_requires_consent_and_no_training(monkeypatch):
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)

    # Even with ZDR/no-training (Cloudflare), missing source_consent_granted MUST reject private material
    ctx_no_consent = AIOperationContext(
        operation_id="priv-1",
        task=EducationalTaskCategory.NOTES_GENERATION,
        privacy_classification=PrivacyClassification.USER_PROVIDED_ACADEMIC,
        contains_private_source_material=True,
        source_consent_granted=False,
        bypass_qualification_check=True,
    )
    ok_cf, reason_cf = ModelRegistry.is_eligible_for_context(
        "@cf/google/gemma-4-26b-a4b-it", ctx_no_consent, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert not ok_cf
    assert "consent" in reason_cf.lower()

    # With consent granted: Cloudflare (ZDR + no_training) is eligible, Gemini Free (opt_in_or_review) is blocked
    ctx_with_consent = ctx_no_consent.model_copy(update={"source_consent_granted": True})
    ok_cf2, _ = ModelRegistry.is_eligible_for_context(
        "@cf/google/gemma-4-26b-a4b-it", ctx_with_consent, AuthorizationEnvironment.RESTRICTED_DEV
    )
    ok_gem, reason_gem = ModelRegistry.is_eligible_for_context(
        "gemini-3.5-flash-lite", ctx_with_consent, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert ok_cf2
    assert not ok_gem
    assert "privacy" in reason_gem.lower()


def test_deprecated_and_unqualified_models_rejected_in_restricted_dev():
    ctx = AIOperationContext(
        operation_id="dep-1",
        task=EducationalTaskCategory.NOTES_GENERATION,
    )
    ok_dep, reason_dep = ModelRegistry.is_eligible_for_context(
        "llama-3.3-70b-versatile", ctx, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert not ok_dep
    assert "deprecated" in reason_dep.lower()

    ok_uneval, reason_uneval = ModelRegistry.is_eligible_for_context(
        "@cf/google/gemma-4-26b-a4b-it", ctx, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert not ok_uneval
    assert "not authorized" in reason_uneval.lower()


def test_atomic_reservation_uncertain_consumption_and_no_stale_locks(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")

    res = AIQuotaManager.reserve_quota(
        mem_session, student_id=99, provider_id="gemini", model_id="gemini-3.5-flash-lite",
        task_category="notes_generation", estimated_tokens=1000,
    )
    # Second concurrent reservation for same student fails
    with pytest.raises(Exception):
        AIQuotaManager.reserve_quota(
            mem_session, student_id=99, provider_id="gemini", model_id="gemini-3.5-flash-lite",
            task_category="notes_generation", estimated_tokens=1000,
        )

    # Releasing reservation frees concurrency slot cleanly
    AIQuotaManager.release_reservation(mem_session, res.reservation_id)
    res2 = AIQuotaManager.reserve_quota(
        mem_session, student_id=99, provider_id="gemini", model_id="gemini-3.5-flash-lite",
        task_category="notes_generation", estimated_tokens=1000,
    )
    # Uncertain consumption counts tokens for 24h while releasing active concurrency slot
    AIQuotaManager.record_uncertain_consumption(mem_session, res2.reservation_id, 1500)
    snap = AIQuotaManager.get_student_quota_snapshot(mem_session, 99)
    assert snap["active_concurrent"] == 0
    assert snap["daily_tokens_reserved"] == 1500


def test_parent_job_budget_and_providers_telemetry(mem_session: Session):
    ctx = AIOperationContext(
        operation_id="parent-job-1",
        task=EducationalTaskCategory.QUESTION_GENERATION,
        max_calls=2,
        max_tokens=1000,
    )
    assert ctx.can_call()[0]
    ctx.record_call_consumption(600)
    assert ctx.can_call()[0]
    ctx.record_call_consumption(400)
    ok, reason = ctx.can_call()
    assert not ok
    assert "budget exhausted" in reason.lower()

    AIHealthTracker._health_map.clear()
    telemetry = AIQuotaManager.get_providers_quota_telemetry(mem_session)
    pids = {t["provider_id"] for t in telemetry}
    assert {"gemini", "groq", "openrouter", "cloudflare"}.issubset(pids)
    gem = next(t for t in telemetry if t["provider_id"] == "gemini")
    assert gem["limits_verified"] is False
    assert gem["limits"]["tokens_per_day"] is None
    cf = next(t for t in telemetry if t["provider_id"] == "cloudflare")
    assert cf["limits"]["neurons_per_day"] == 10000.0
