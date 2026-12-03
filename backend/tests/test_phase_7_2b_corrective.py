"""Phase 7.2B Corrective Verification Test Suite.

Contains rigorous offline live-mode multi-provider failover tests, atomic concurrency safety tests
with SQLite, composite operation budget tests, scoped idempotency, and provenance preservation tests.
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from typing import List
from unittest.mock import AsyncMock, patch
from concurrent.futures import ThreadPoolExecutor
from pydantic import BaseModel
from sqlmodel import Session, select, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.models.student import Student
from app.models.ai_usage import AIOperation, AIQuotaReservation, AIProviderCall
from app.services.ai.types import (
    EducationalTaskCategory,
    AIOperationContext,
    ModelQualificationStatus,
    ProviderHealthStatus,
    AIResponseMetadata,
    AIUsageMetadata,
    AIProviderID,
)
from app.services.ai.errors import (
    AIUnavailableError,
    EducationalQualificationRequiredError,
    AIRateLimitError,
    ProviderUnavailableError,
)
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.execution_controller import AIExecutionController


class DummySchema(BaseModel):
    __test__ = False
    summary: str
    points: List[str]


@pytest.fixture(name="clean_ai_state")
def clean_ai_state_fixture():
    AIHealthTracker.reset_all()
    # Save original settings
    orig_mode = settings.AI_MODE
    orig_free_only = settings.AI_FREE_ONLY
    orig_g_key = settings.GEMINI_API_KEY
    orig_g_en = settings.GEMINI_ENABLED
    orig_gr_key = settings.GROQ_API_KEY
    orig_gr_en = settings.GROQ_ENABLED
    orig_gr_model = settings.GROQ_MODEL
    orig_or_key = settings.OPENROUTER_API_KEY
    orig_or_en = settings.OPENROUTER_ENABLED
    orig_or_model = settings.OPENROUTER_MODEL

    # Configure offline live mode with synthetic credentials
    settings.AI_MODE = "live"
    settings.AI_FREE_ONLY = True
    settings.GEMINI_API_KEY = "synthetic-gemini-key"
    settings.GEMINI_ENABLED = True
    settings.GROQ_API_KEY = "synthetic-groq-key"
    settings.GROQ_ENABLED = True
    settings.GROQ_MODEL = "llama-3.3-70b-versatile"
    settings.OPENROUTER_API_KEY = "synthetic-or-key"
    settings.OPENROUTER_ENABLED = True
    settings.OPENROUTER_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

    g_prov = ProviderRegistry.get("gemini")
    gr_prov = ProviderRegistry.get("groq")
    or_prov = ProviderRegistry.get("openrouter")
    orig_g_prov_key = g_prov.api_key if g_prov else ""
    orig_gr_prov_key = gr_prov.api_key if gr_prov else ""
    orig_or_prov_key = or_prov.api_key if or_prov else ""

    if g_prov:
        g_prov.api_key = "synthetic-gemini-key"
    if gr_prov:
        gr_prov.api_key = "synthetic-groq-key"
    if or_prov:
        or_prov.api_key = "synthetic-or-key"

    # Temporarily qualify candidate models for offline test routing
    groq_m = ModelRegistry.get("llama-3.3-70b-versatile")
    orig_groq_status = groq_m.qualification_status if groq_m else None
    if groq_m:
        groq_m.qualification_status = ModelQualificationStatus.TASK_QUALIFIED
        groq_m.allowed_task_categories = [EducationalTaskCategory.NOTES_GENERATION]

    or_m = ModelRegistry.get("meta-llama/llama-3.3-70b-instruct:free")
    orig_or_status = or_m.qualification_status if or_m else None
    if or_m:
        or_m.qualification_status = ModelQualificationStatus.TASK_QUALIFIED
        or_m.allowed_task_categories = [EducationalTaskCategory.NOTES_GENERATION]

    yield

    # Restore original state
    AIHealthTracker.reset_all()
    settings.AI_MODE = orig_mode
    settings.AI_FREE_ONLY = orig_free_only
    settings.GEMINI_API_KEY = orig_g_key
    settings.GEMINI_ENABLED = orig_g_en
    settings.GROQ_API_KEY = orig_gr_key
    settings.GROQ_ENABLED = orig_gr_en
    settings.GROQ_MODEL = orig_gr_model
    settings.OPENROUTER_API_KEY = orig_or_key
    settings.OPENROUTER_ENABLED = orig_or_en
    settings.OPENROUTER_MODEL = orig_or_model
    if g_prov:
        g_prov.api_key = orig_g_prov_key
    if gr_prov:
        gr_prov.api_key = orig_gr_prov_key
    if or_prov:
        or_prov.api_key = orig_or_prov_key
    if groq_m and orig_groq_status:
        groq_m.qualification_status = orig_groq_status
    if or_m and orig_or_status:
        or_m.qualification_status = orig_or_status


@pytest.fixture(name="live_test_session")
def live_test_session_fixture():
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        student = Student(id=1, email="test_student@college.edu", full_name="Test Student", hashed_password="pw")
        session.add(student)
        session.commit()
        yield session
    SQLModel.metadata.drop_all(test_engine)


@pytest.mark.anyio
async def test_offline_live_mode_gemini_success(clean_ai_state, live_test_session: Session):
    """Scenario 1: In LIVE mode, Gemini succeeds on first attempt. Groq, OpenRouter, and Mock are NOT called."""
    gemini_prov = ProviderRegistry.get("gemini")
    groq_prov = ProviderRegistry.get("groq")
    or_prov = ProviderRegistry.get("openrouter")

    mock_resp = (
        DummySchema(summary="Success Notes", points=["P1"]),
        AIResponseMetadata(provider_id="gemini", model_id="gemini-2.5-flash", execution_mode="live", provenance="ai_live")
    )

    with patch.object(gemini_prov, "generate_structured", new_callable=AsyncMock) as m_gemini, \
         patch.object(groq_prov, "generate_structured", new_callable=AsyncMock) as m_groq, \
         patch.object(or_prov, "generate_structured", new_callable=AsyncMock) as m_or:

        m_gemini.return_value = mock_resp

        context = AIOperationContext(
            operation_id=str(uuid.uuid4()),
            student_id=1,
            task=EducationalTaskCategory.NOTES_GENERATION
        )

        res, meta = await AIExecutionController.execute_structured(
            context=context,
            system_prompt="sys",
            user_prompt="user",
            response_schema=DummySchema,
            session=live_test_session
        )

        assert meta.provider_id == "gemini"
        assert meta.provenance == "ai_live"
        assert m_gemini.call_count == 1
        assert m_groq.call_count == 0
        assert m_or.call_count == 0


@pytest.mark.anyio
async def test_offline_live_mode_gemini_429_failover_to_groq(clean_ai_state, live_test_session: Session):
    """Scenario 2: Gemini returns 429; system fails over to Groq. OpenRouter and Mock are NOT called."""
    gemini_prov = ProviderRegistry.get("gemini")
    groq_prov = ProviderRegistry.get("groq")
    or_prov = ProviderRegistry.get("openrouter")

    mock_groq_resp = (
        DummySchema(summary="Groq Notes", points=["G1"]),
        AIResponseMetadata(provider_id="groq", model_id="llama-3.3-70b-versatile", execution_mode="live", provenance="ai_live")
    )

    with patch.object(gemini_prov, "generate_structured", new_callable=AsyncMock) as m_gemini, \
         patch.object(groq_prov, "generate_structured", new_callable=AsyncMock) as m_groq, \
         patch.object(or_prov, "generate_structured", new_callable=AsyncMock) as m_or:

        m_gemini.side_effect = AIRateLimitError("Gemini 429 quota exhausted", retry_after_seconds=60)
        m_groq.return_value = mock_groq_resp

        context = AIOperationContext(
            operation_id=str(uuid.uuid4()),
            student_id=1,
            task=EducationalTaskCategory.NOTES_GENERATION
        )

        res, meta = await AIExecutionController.execute_structured(
            context=context,
            system_prompt="sys",
            user_prompt="user",
            response_schema=DummySchema,
            session=live_test_session
        )

        assert meta.provider_id == "groq"
        assert meta.provenance == "ai_live"
        assert m_gemini.call_count == 1
        assert m_groq.call_count == 1
        assert m_or.call_count == 0
        assert not AIHealthTracker.is_healthy("gemini")


@pytest.mark.anyio
async def test_offline_live_mode_gemini_429_groq_503_failover_to_openrouter(clean_ai_state, live_test_session: Session):
    """Scenario 3: Gemini returns 429 and Groq returns 503; system fails over to OpenRouter."""
    gemini_prov = ProviderRegistry.get("gemini")
    groq_prov = ProviderRegistry.get("groq")
    or_prov = ProviderRegistry.get("openrouter")

    mock_or_resp = (
        DummySchema(summary="OpenRouter Notes", points=["OR1"]),
        AIResponseMetadata(provider_id="openrouter", model_id="meta-llama/llama-3.3-70b-instruct:free", execution_mode="live", provenance="ai_live")
    )

    with patch.object(gemini_prov, "generate_structured", new_callable=AsyncMock) as m_gemini, \
         patch.object(groq_prov, "generate_structured", new_callable=AsyncMock) as m_groq, \
         patch.object(or_prov, "generate_structured", new_callable=AsyncMock) as m_or:

        m_gemini.side_effect = AIRateLimitError("Gemini 429")
        m_groq.side_effect = ProviderUnavailableError("Groq 503")
        m_or.return_value = mock_or_resp

        context = AIOperationContext(
            operation_id=str(uuid.uuid4()),
            student_id=1,
            task=EducationalTaskCategory.NOTES_GENERATION
        )

        res, meta = await AIExecutionController.execute_structured(
            context=context,
            system_prompt="sys",
            user_prompt="user",
            response_schema=DummySchema,
            session=live_test_session
        )

        assert meta.provider_id == "openrouter"
        assert m_gemini.call_count == 1
        assert m_groq.call_count == 1
        assert m_or.call_count == 1


@pytest.mark.anyio
async def test_offline_live_mode_all_fail_closed_no_silent_mock(clean_ai_state, live_test_session: Session):
    """Scenario 4: All live providers fail; raises fail-closed error. Mock is NEVER invoked!"""
    gemini_prov = ProviderRegistry.get("gemini")
    groq_prov = ProviderRegistry.get("groq")
    or_prov = ProviderRegistry.get("openrouter")

    with patch.object(gemini_prov, "generate_structured", new_callable=AsyncMock) as m_gemini, \
         patch.object(groq_prov, "generate_structured", new_callable=AsyncMock) as m_groq, \
         patch.object(or_prov, "generate_structured", new_callable=AsyncMock) as m_or:

        m_gemini.side_effect = AIRateLimitError("Gemini 429")
        m_groq.side_effect = ProviderUnavailableError("Groq 503")
        m_or.side_effect = AIRateLimitError("OpenRouter 429")

        context = AIOperationContext(
            operation_id=str(uuid.uuid4()),
            student_id=1,
            task=EducationalTaskCategory.NOTES_GENERATION
        )

        with pytest.raises((AIRateLimitError, AIUnavailableError)):
            await AIExecutionController.execute_structured(
                context=context,
                system_prompt="sys",
                user_prompt="user",
                response_schema=DummySchema,
                session=live_test_session
            )

        assert m_gemini.call_count == 1
        assert m_groq.call_count == 1
        assert m_or.call_count == 1


def test_atomic_concurrency_race_condition_safe():
    """Scenario 8 (Atomic Concurrency): Multiple threads compete for the 1 remaining quota slot.
    Guarantees exactly 1 succeeds and others get rejected with AIRateLimitError.
    """
    shared_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(shared_engine)

    # Seed student and 14 completed operations (limit is 15/hr)
    with Session(shared_engine) as init_session:
        student = Student(id=99, email="race_student@college.edu", full_name="Race Student", hashed_password="pw")
        init_session.add(student)
        init_session.commit()

        for i in range(14):
            op = AIOperation(
                operation_id=f"race-fill-{i}",
                student_id=99,
                task_category="notes_generation",
                execution_mode="live",
                status="completed",
                total_tokens=100,
                created_at=datetime.now(timezone.utc)
            )
            init_session.add(op)
        init_session.commit()

    success_count = 0
    rejection_count = 0

    def attempt_reservation(worker_id: int):
        with Session(shared_engine) as worker_session:
            try:
                res = AIQuotaManager.reserve_quota(
                    session=worker_session,
                    student_id=99,
                    provider_id="mock",
                    model_id="mock-academic-engine",
                    task_category="notes_generation",
                    estimated_tokens=500
                )
                return True, res.reservation_id
            except AIRateLimitError:
                return False, "rate_limited"

    # Launch 5 concurrent threads competing for the 1 remaining slot
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(attempt_reservation, i) for i in range(5)]
        results = [f.result() for f in futures]

    for ok, info in results:
        if ok:
            success_count += 1
        else:
            rejection_count += 1

    assert success_count == 1, f"Expected exactly 1 successful reservation, got {success_count}"
    assert rejection_count == 4, f"Expected 4 rejections, got {rejection_count}"
    SQLModel.metadata.drop_all(shared_engine)


def test_composite_operation_budget_and_deadline():
    """Scenario 9 (Composite Budget): Context enforces call budget and deadline."""
    # 1. Call budget exhausted
    ctx = AIOperationContext(
        operation_id="comp-op-test",
        student_id=1,
        task=EducationalTaskCategory.NOTES_GENERATION,
        call_budget=3,
        calls_made=3
    )
    can_call, msg = ctx.can_call()
    assert not can_call
    assert "budget exhausted" in msg.lower()

    # 2. Deadline exceeded
    ctx_past = AIOperationContext(
        operation_id="comp-op-deadline",
        student_id=1,
        task=EducationalTaskCategory.NOTES_GENERATION,
        deadline=datetime.now(timezone.utc) - timedelta(seconds=10)
    )
    can_call_d, msg_d = ctx_past.can_call()
    assert not can_call_d
    assert "deadline exceeded" in msg_d.lower()


@pytest.mark.anyio
async def test_scoped_idempotency_and_privacy(live_test_session: Session):
    """Scenario 10 (Scoped Idempotency): Student A cannot see Student B's cached result."""
    # Seed Student 2
    student2 = Student(id=2, email="student2@college.edu", full_name="Student 2", hashed_password="pw")
    live_test_session.add(student2)
    live_test_session.commit()

    # Completed operation for Student 1
    op1 = AIOperation(
        operation_id="idemp-s1-op",
        idempotency_key="secret-key-42",
        student_id=1,
        task_category=EducationalTaskCategory.NOTES_GENERATION.value,
        execution_mode="live",
        status="completed",
        total_tokens=300,
        final_outcome=DummySchema(summary="Student 1 Private Notes", points=["S1"]).model_dump_json(),
        created_at=datetime.now(timezone.utc)
    )
    live_test_session.add(op1)
    call1 = AIProviderCall(
        operation_id="idemp-s1-op",
        provider_id="gemini",
        requested_model="gemini-2.5-flash",
        actual_model="gemini-2.5-flash",
        status="success",
        total_tokens=300,
        latency_ms=95.0
    )
    live_test_session.add(call1)
    live_test_session.commit()

    # Query with Student 1 (cache hit, original provenance preserved)
    ctx1 = AIOperationContext(
        operation_id="req-s1",
        student_id=1,
        task=EducationalTaskCategory.NOTES_GENERATION,
        idempotency_key="secret-key-42"
    )
    res1, meta1 = await AIExecutionController.execute_structured(
        context=ctx1,
        system_prompt="sys",
        user_prompt="user",
        response_schema=DummySchema,
        session=live_test_session
    )
    assert meta1.provenance == "cached"
    assert "gemini" in meta1.model_id
    assert res1.summary == "Student 1 Private Notes"

    # Query with Student 2 using the same key must NOT retrieve Student 1's data
    res_s2 = AIExecutionController.get_idempotent_result(
        idempotency_key="secret-key-42",
        session=live_test_session,
        student_id=2,
        task_category=EducationalTaskCategory.NOTES_GENERATION.value
    )
    assert res_s2 is None
