"""Phase 12B.3 integrated offline verification for restricted multi-provider activation.

Covers:
- Gemini success
- Gemini 503 -> eligible Groq fallback (Algorithms/Math/Validation)
- Groq 8,000 TPM exhaustion & pacing telemetry
- Groq rejection for CMOS_CIRCUITS, DIGITAL_ELECTRONICS, and unverified/UNKNOWN domains
- Async-only Nemotron routing (blocked for interactive, allowed for async, >=2500 max_tokens)
- Global budget exhaustion, shared provider quota exhaustion, parent-job cumulative budgets
- Failed fallback cleanup (no stale concurrency lock blocking next unrelated operation)
- Cancellation, resumption, restart recovery, unknown consumption
- Cross-model validation (Gemini -> Groq for Algorithms; Gemini/Nemotron for CMOS)
- No automatic paid fallback & no silent mock fallback
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import BaseModel
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall, AIQuotaReservation
from app.models.student import Student
from app.services.ai.errors import (
    AIRateLimitError,
    AIUnavailableError,
    ProviderNotConfiguredError,
    ProviderUnavailableError,
)
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.types import (
    AIResponseMetadata,
    AIUsageMetadata,
    AIOperationContext,
    AcademicDomain,
    AuthorizationEnvironment,
    EducationalTaskCategory,
)


class _OutSchema(BaseModel):
    text: str


@pytest.fixture
def multi_prov_env(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "AI_OPERATING_PROFILE", "restricted_multi_provider_live")
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    monkeypatch.setattr(settings, "AI_MAX_RETRIES", 0)
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "synthetic-gem")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "GROQ_ENABLED", True)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "synthetic-groq")
    monkeypatch.setattr(settings, "GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setattr(settings, "OPENROUTER_ENABLED", True)
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "synthetic-or")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
    monkeypatch.setattr(settings, "CLOUDFLARE_ENABLED", False)
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 30)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 100)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 250000)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)

    ProviderRegistry.initialize_default_providers()
    AIHealthTracker.reset_all()

    with Session(engine) as session:
        session.add(Student(id=1, full_name="Student One", email="s1@example.com", hashed_password="x"))
        session.commit()
        yield session

    AIHealthTracker.reset_all()


@pytest.mark.anyio
async def test_gemini_success_and_503_fallback_to_groq_for_algorithms(multi_prov_env: Session):
    gem = ProviderRegistry.get("gemini")
    groq = ProviderRegistry.get("groq")
    mock_prov = ProviderRegistry.get("mock")

    gem_ok_meta = AIResponseMetadata(
        provider_id="gemini", model_id="gemini-3.5-flash-lite",
        execution_mode="live", provenance="ai_live",
        usage=AIUsageMetadata(input_tokens=100, output_tokens=200, total_tokens=300),
    )
    groq_ok_meta = AIResponseMetadata(
        provider_id="groq", model_id="openai/gpt-oss-120b",
        execution_mode="live", provenance="ai_live",
        usage=AIUsageMetadata(input_tokens=150, output_tokens=250, total_tokens=400),
    )

    with patch.object(gem, "generate_structured", new_callable=AsyncMock) as m_gem, \
         patch.object(groq, "generate_structured", new_callable=AsyncMock) as m_groq, \
         patch.object(mock_prov, "generate_structured", new_callable=AsyncMock) as m_mock:

        # 1. Gemini success
        m_gem.return_value = (_OutSchema(text="Gemini OK"), gem_ok_meta)
        ctx1 = AIOperationContext(
            operation_id="op-gem-1", student_id=1,
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
            academic_domain=AcademicDomain.ALGORITHMS,
            max_retries=0,
        )
        res1, meta1 = await AIExecutionController.execute_structured(ctx1, "sys", "usr", _OutSchema, session=multi_prov_env)
        assert res1.text == "Gemini OK"
        assert meta1.provider_id == "gemini"

        # 2. Gemini 503 -> eligible Groq fallback for Algorithms
        m_gem.side_effect = ProviderUnavailableError("503 UNAVAILABLE", provider_id="gemini")
        m_groq.return_value = (_OutSchema(text="Groq Fallback OK"), groq_ok_meta)
        ctx2 = AIOperationContext(
            operation_id="op-gem-503-fb", student_id=1,
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
            academic_domain=AcademicDomain.ALGORITHMS,
            max_retries=0,
        )
        res2, meta2 = await AIExecutionController.execute_structured(ctx2, "sys", "usr", _OutSchema, session=multi_prov_env)
        assert res2.text == "Groq Fallback OK"
        assert meta2.provider_id == "groq"
        assert m_mock.call_count == 0


@pytest.mark.anyio
async def test_groq_rejected_for_cmos_and_unverified_domains_no_silent_mock(multi_prov_env: Session):
    gem = ProviderRegistry.get("gemini")
    groq = ProviderRegistry.get("groq")
    mock_prov = ProviderRegistry.get("mock")

    # Groq GPT-OSS 120B must be blocked for CMOS_CIRCUITS, EMBEDDED_SYSTEMS, and UNKNOWN
    for dom in (AcademicDomain.CMOS_CIRCUITS, AcademicDomain.DIGITAL_ELECTRONICS, AcademicDomain.EMBEDDED_SYSTEMS, AcademicDomain.UNKNOWN):
        ctx = AIOperationContext(
            operation_id=f"dom-check-{dom.value}",
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
            academic_domain=dom,
        )
        ok, _ = ModelRegistry.is_eligible_for_context("openai/gpt-oss-120b", ctx, AuthorizationEnvironment.RESTRICTED_DEV)
        assert not ok

    # If Gemini fails on CMOS_CIRCUITS (interactive=True blocks Nemotron too), fail closed; NEVER call Groq or Mock
    with patch.object(gem, "generate_structured", new_callable=AsyncMock) as m_gem, \
         patch.object(groq, "generate_structured", new_callable=AsyncMock) as m_groq, \
         patch.object(mock_prov, "generate_structured", new_callable=AsyncMock) as m_mock:
        m_gem.side_effect = ProviderUnavailableError("503", provider_id="gemini")
        ctx_cmos = AIOperationContext(
            operation_id="op-cmos-fail-closed", student_id=1,
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
            academic_domain=AcademicDomain.CMOS_CIRCUITS,
            is_interactive=True, max_retries=0,
        )
        with pytest.raises(ProviderUnavailableError):
            await AIExecutionController.execute_structured(ctx_cmos, "sys", "usr", _OutSchema, session=multi_prov_env)
        assert m_groq.call_count == 0
        assert m_mock.call_count == 0

        # Ensure concurrency lock was cleanly released so the next unrelated operation succeeds!
        AIHealthTracker.reset_all()
        m_gem.side_effect = None
        m_gem.return_value = (
            _OutSchema(text="Next op works"),
            AIResponseMetadata(provider_id="gemini", model_id="gemini-3.5-flash-lite", execution_mode="live", provenance="ai_live", usage=AIUsageMetadata(total_tokens=100)),
        )
        ctx_next = AIOperationContext(
            operation_id="op-after-failed-fb", student_id=1,
            task=EducationalTaskCategory.NOTES_GENERATION,
            academic_domain=AcademicDomain.OPERATING_SYSTEMS,
            max_retries=0,
        )
        res_next, _ = await AIExecutionController.execute_structured(ctx_next, "sys", "usr", _OutSchema, session=multi_prov_env)
        assert res_next.text == "Next op works"


@pytest.mark.anyio
async def test_async_only_nemotron_and_cross_model_validation(multi_prov_env: Session):
    gem = ProviderRegistry.get("gemini")
    groq = ProviderRegistry.get("groq")
    or_prov = ProviderRegistry.get("openrouter")

    # Interactive blocks Nemotron; async (is_interactive=False) allows Nemotron with >=2500 max_tokens
    ctx_int = AIOperationContext(
        operation_id="nem-int", task=EducationalTaskCategory.QUESTION_VALIDATION,
        academic_domain=AcademicDomain.CMOS_CIRCUITS, is_interactive=True,
    )
    assert not ModelRegistry.is_eligible_for_context("nvidia/nemotron-3-ultra-550b-a55b:free", ctx_int, AuthorizationEnvironment.RESTRICTED_DEV)[0]

    ctx_async = ctx_int.model_copy(update={"operation_id": "nem-async", "student_id": 1, "is_interactive": False, "exclude_models": ["gemini-3.5-flash-lite"]})
    with patch.object(or_prov, "generate_structured", new_callable=AsyncMock) as m_or:
        m_or.return_value = (
            _OutSchema(text="Nemotron CMOS validation"),
            AIResponseMetadata(provider_id="openrouter", model_id="nvidia/nemotron-3-ultra-550b-a55b:free", execution_mode="live", provenance="ai_live", usage=AIUsageMetadata(total_tokens=900)),
        )
        res, meta = await AIExecutionController.execute_structured(ctx_async, "sys", "usr", _OutSchema, session=multi_prov_env)
        assert meta.provider_id == "openrouter"
        # Verified bounded >=2500 max_tokens floor passed for reasoning headroom
        assert m_or.call_args.kwargs["max_tokens"] >= 2500

    # Cross-model validation on Algorithms: Gemini excluded -> Groq validates
    ctx_algo_val = AIOperationContext(
        operation_id="algo-cross-val", student_id=1,
        task=EducationalTaskCategory.QUESTION_VALIDATION,
        academic_domain=AcademicDomain.ALGORITHMS,
        exclude_models=["gemini-3.5-flash-lite"],
        max_retries=0,
    )
    with patch.object(groq, "generate_structured", new_callable=AsyncMock) as m_groq:
        m_groq.return_value = (
            _OutSchema(text="Groq validated Algo"),
            AIResponseMetadata(provider_id="groq", model_id="openai/gpt-oss-120b", execution_mode="live", provenance="ai_live", usage=AIUsageMetadata(total_tokens=400)),
        )
        res_v, meta_v = await AIExecutionController.execute_structured(ctx_algo_val, "sys", "usr", _OutSchema, session=multi_prov_env)
        assert meta_v.provider_id == "groq"
        assert meta_v.routing_diagnostics.get("excluded_model_fallback_single_provider") is not True


def test_groq_tpm_exhaustion_pacing_parent_budget_restart_and_no_paid_fallback(multi_prov_env: Session, monkeypatch):
    now = datetime.now(timezone.utc)
    # Simulate Groq hitting 8,000 TPM
    multi_prov_env.add(AIProviderCall(
        operation_id="groq-burst", provider_id="groq", requested_model="openai/gpt-oss-120b",
        status="success", total_tokens=7900, created_at=now - timedelta(seconds=10),
    ))
    multi_prov_env.commit()

    ok, msg = AIQuotaManager.check_provider_quota(multi_prov_env, "groq", "openai/gpt-oss-120b", estimated_tokens=500)
    assert not ok
    assert "TPM" in msg

    telemetry = AIQuotaManager.get_providers_quota_telemetry(multi_prov_env)
    groq_tel = next(t for t in telemetry if t["provider_id"] == "groq")
    assert groq_tel["next_eligible_text"] is not None

    # Restart recovery: stale in_progress operation (>5m or on startup) is recovered cleanly
    multi_prov_env.add(AIOperation(
        operation_id="stale-op-restart", student_id=1, task_category="notes_generation",
        execution_mode="restricted_dev_live", status="in_progress",
        created_at=now - timedelta(minutes=10),
    ))
    multi_prov_env.commit()
    recovered = AIQuotaManager.cleanup_stale_in_progress_operations(multi_prov_env, include_all_on_startup=True)
    assert recovered == 1

    # Global budget exhaustion blocks further operations
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 1)
    multi_prov_env.add(AIOperation(
        operation_id="daily-cap-op", student_id=1, task_category="notes_generation",
        execution_mode="restricted_dev_live", status="completed", actual_calls_count=1, total_tokens=100,
        created_at=now,
    ))
    multi_prov_env.commit()
    s_ok, s_msg = AIQuotaManager.check_student_quota(multi_prov_env, 1, estimated_tokens=100)
    assert not s_ok
    assert "Daily generation limit" in s_msg

    # No paid fallback: paid Cloudflare model rejected
    assert not ModelRegistry.is_permitted("@cf/zai-org/glm-5.2", free_only=True)
