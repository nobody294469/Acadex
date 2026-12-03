import uuid
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, patch
from pydantic import BaseModel
from sqlmodel import Session, SQLModel, create_engine, select
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall, AIQuotaReservation
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.schemas.study_guide import (
    GenerationScopeInput,
    StudyGuideCreateRequest,
    StudyGuideSectionContent,
    TopicContentBlock,
)
from app.services.ai.errors import AIRateLimitError, ProviderUnavailableError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.types import (
    AIMode,
    AIOperationContext,
    AIResponseMetadata,
    AIUsageMetadata,
    EducationalTaskCategory,
)
from app.services.study_guide_service import StudyGuideService


class _DummySchema(BaseModel):
    answer: str


@pytest.fixture
def mem_session():
    AIHealthTracker._health_map.clear()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _seed_student_course(session: Session):
    student = Student(email=f"qa_{uuid.uuid4().hex[:6]}@example.com", hashed_password="x", full_name="QA")
    session.add(student)
    session.commit()
    session.refresh(student)

    subj = Subject(student_id=student.id, name="Embedded Systems")
    session.add(subj)
    session.commit()
    session.refresh(subj)

    u1 = Unit(subject_id=subj.id, title="Unit I: Intro", order=1)
    u2 = Unit(subject_id=subj.id, title="Unit IV: ARM Cortex", order=2)
    session.add(u1)
    session.add(u2)
    session.commit()
    session.refresh(u1)
    session.refresh(u2)

    t1 = Topic(unit_id=u1.id, title="CISC vs RISC", order=1)
    t2 = Topic(unit_id=u1.id, title="Microcontrollers", order=2)
    t3 = Topic(unit_id=u2.id, title="Cortex-M3 Pipeline", order=1)
    session.add_all([t1, t2, t3])
    session.commit()
    for t in (t1, t2, t3):
        session.refresh(t)
    return student, subj, u1, u2, [t1, t2, t3]


@pytest.mark.anyio
async def test_single_live_generation_does_not_self_block_under_concurrency_1(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-key")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "GROQ_ENABLED", False)
    monkeypatch.setattr(settings, "OPENROUTER_ENABLED", False)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 12)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 35)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 80000)

    student, subj, _, _, _ = _seed_student_course(mem_session)

    fake_provider = type("FakeProv", (), {})()
    fake_provider.is_configured = lambda: True
    fake_provider.generate_structured = AsyncMock(
        return_value=(
            _DummySchema(answer="ok"),
            AIResponseMetadata(
                provider_id="gemini",
                model_id="gemini-3.5-flash-lite",
                execution_mode="restricted_dev_live",
                usage=AIUsageMetadata(input_tokens=100, output_tokens=120, total_tokens=220),
                provenance="ai_live",
            ),
        )
    )

    with patch.object(ProviderRegistry, "get", return_value=fake_provider):
        ctx = AIOperationContext(
            operation_id=str(uuid.uuid4()),
            student_id=student.id,
            subject_id=subj.id,
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
        )
        res, meta = await AIExecutionController.execute_structured(
            context=ctx,
            system_prompt="sys",
            user_prompt="usr",
            response_schema=_DummySchema,
            session=mem_session,
        )
        assert res.answer == "ok"
        assert meta.provenance == "ai_live"

    snap = AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)
    assert snap["active_concurrent"] == 0
    assert snap["hourly_used"] == 1


@pytest.mark.anyio
async def test_failed_generation_releases_concurrency_and_pre_dispatch_rejection_records_zero_calls(
    mem_session: Session, monkeypatch
):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-key")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)
    monkeypatch.setattr(settings, "AI_MAX_RETRIES", 0)

    student, subj, _, _, _ = _seed_student_course(mem_session)

    # 1. Active in_progress op blocks a second independent op pre-dispatch
    active_op = AIOperation(
        operation_id="active-live-op-1",
        student_id=student.id,
        subject_id=subj.id,
        task_category="notes_generation",
        execution_mode="restricted_dev_live",
        status="in_progress",
        created_at=datetime.now(timezone.utc),
    )
    mem_session.add(active_op)
    mem_session.commit()

    ctx2 = AIOperationContext(
        operation_id="competing-op-2",
        student_id=student.id,
        subject_id=subj.id,
        task=EducationalTaskCategory.DETAILED_EXPLANATION,
    )
    with pytest.raises(AIRateLimitError) as exc_info:
        await AIExecutionController.execute_structured(
            context=ctx2,
            system_prompt="sys",
            user_prompt="usr",
            response_schema=_DummySchema,
            session=mem_session,
        )
    assert "notes generation" in str(exc_info.value).lower()

    # 2. Recover active_op on simulated startup -> slot is freed
    AIQuotaManager.cleanup_stale_in_progress_operations(mem_session, include_all_on_startup=True)
    snap_after = AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)
    assert snap_after["active_concurrent"] == 0

    # 3. Provider failure releases concurrency slot immediately
    failing_prov = type("FailProv", (), {})()
    failing_prov.is_configured = lambda: True
    failing_prov.generate_structured = AsyncMock(side_effect=ProviderUnavailableError("503 down"))

    with patch.object(ProviderRegistry, "get", return_value=failing_prov):
        ctx3 = AIOperationContext(
            operation_id="fail-op-3",
            student_id=student.id,
            subject_id=subj.id,
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
        )
        with pytest.raises(ProviderUnavailableError):
            await AIExecutionController.execute_structured(
                context=ctx3,
                system_prompt="sys",
                user_prompt="usr",
                response_schema=_DummySchema,
                session=mem_session,
            )

    snap_post_fail = AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)
    assert snap_post_fail["active_concurrent"] == 0


def test_stale_in_progress_recovery_preserves_in_flight_uncertainty(mem_session: Session):
    student, subj, _, _, _ = _seed_student_course(mem_session)
    old_ts = datetime.now(timezone.utc) - timedelta(minutes=10)

    op_no_call = AIOperation(
        operation_id="stale-no-call",
        student_id=student.id,
        subject_id=subj.id,
        task_category="notes_generation",
        execution_mode="restricted_dev_live",
        status="in_progress",
        created_at=old_ts,
    )
    op_in_flight = AIOperation(
        operation_id="stale-in-flight",
        student_id=student.id,
        subject_id=subj.id,
        task_category="notes_generation",
        execution_mode="restricted_dev_live",
        status="in_progress",
        created_at=old_ts,
    )
    call_in_flight = AIProviderCall(
        operation_id="stale-in-flight",
        provider_id="gemini",
        requested_model="gemini-3.5-flash-lite",
        status="in_progress",
        created_at=old_ts,
    )
    mem_session.add_all([op_no_call, op_in_flight, call_in_flight])
    mem_session.commit()

    recovered = AIQuotaManager.cleanup_stale_in_progress_operations(mem_session, include_all_on_startup=False)
    assert recovered == 2

    mem_session.refresh(op_no_call)
    mem_session.refresh(op_in_flight)
    assert op_no_call.status == "failed"
    assert op_in_flight.status == "uncertain_consumed"
    assert op_in_flight.unknown_tokens_count == 1


@pytest.mark.anyio
async def test_study_guide_zero_completed_sections_has_pending_provenance(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-key")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")

    student, subj, u1, _, topics = _seed_student_course(mem_session)
    req = StudyGuideCreateRequest(
        subject_id=subj.id,
        material_type="learn_guide",
        scope=GenerationScopeInput(scope_type="unit", unit_id=u1.id, topic_ids=[]),
        study_purpose="learn_from_scratch",
        format_or_mode="detailed",
        detail_level="standard",
        reuse_strategy="generate_missing",
    )

    with patch.object(
        AIExecutionController,
        "execute_structured",
        new=AsyncMock(side_effect=AIRateLimitError("Simulated quota pause")),
    ):
        detail = await StudyGuideService.create_and_generate(mem_session, student, req)

    assert detail.status == "paused_quota"
    assert detail.completed_sections == 0
    assert detail.provenance == "pending"
    assert detail.unit_ids == [u1.id]
