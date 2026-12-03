import asyncio
import uuid
import pytest
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.models.ai_usage import AIOperation
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.types import AIOperationContext, EducationalTaskCategory
from app.services.study_guide_service import StudyGuideService
from app.schemas.study_guide import StudyGuideCreateRequest, GenerationScopeInput
from app.services.visual_revision_service import VisualRevisionService
from app.schemas.visual_revision import VisualRevisionGenerateRequest


@pytest.fixture
def mem_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_restricted_dev_live_quota_ceilings(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 5)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 10)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 20000)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)

    assert AIQuotaManager.get_effective_student_limits() == (5, 10, 20000, 1)

    student = Student(email="live_qa@example.com", hashed_password="x", full_name="Live QA")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    # Fresh student passes within 20,000 token ceiling
    ok, _ = AIQuotaManager.check_student_quota(mem_session, student.id, estimated_tokens=4000)
    assert ok is True

    # Exceeding 20,000 daily token ceiling is blocked
    ok, msg = AIQuotaManager.check_student_quota(mem_session, student.id, estimated_tokens=20001)
    assert ok is False
    assert "20,000" in msg

    # 1 in-progress operation blocks concurrent dispatch (max_concurrent=1)
    op_active = AIOperation(
        operation_id=str(uuid.uuid4()),
        student_id=student.id,
        task_category="detailed_explanation",
        execution_mode="restricted_dev_live",
        status="in_progress",
        created_at=datetime.now(timezone.utc),
    )
    mem_session.add(op_active)
    mem_session.commit()
    ok, msg = AIQuotaManager.check_student_quota(mem_session, student.id, estimated_tokens=1000)
    assert ok is False
    assert "(1)" in msg

    # Mark completed and add 4 more completed ops -> 5 total in last hour -> hourly ceiling (5) blocks 6th
    op_active.status = "completed"
    op_active.total_tokens = 1000
    for _ in range(4):
        mem_session.add(
            AIOperation(
                operation_id=str(uuid.uuid4()),
                student_id=student.id,
                task_category="detailed_explanation",
                execution_mode="restricted_dev_live",
                status="completed",
                total_tokens=1000,
                created_at=datetime.now(timezone.utc),
            )
        )
    mem_session.commit()
    ok, msg = AIQuotaManager.check_student_quota(mem_session, student.id, estimated_tokens=1000)
    assert ok is False
    assert "5 operations/hr" in msg


def test_restricted_dev_live_candidate_resolution_gemini_only(monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "dummy-offline-test-key")
    monkeypatch.setattr(settings, "GROQ_ENABLED", False)
    monkeypatch.setattr(settings, "OPENROUTER_ENABLED", False)

    ctx = AIOperationContext(
        operation_id="offline-test",
        task=EducationalTaskCategory.DETAILED_EXPLANATION,
        execution_mode="restricted_dev_live",
        is_interactive=True,
    )
    eligible, diag = AIExecutionController._resolve_candidates_with_diagnostics(ctx)
    assert eligible == [("gemini", "gemini-3.5-flash-lite")]
    assert diag["skipped_reasons"].get("groq:openai/gpt-oss-120b") == "provider_disabled"
    assert diag["skipped_reasons"].get("openrouter:nvidia/nemotron-3-ultra-550b-a55b:free") == "provider_disabled"


def test_restricted_dev_live_blocks_entire_course_and_packs(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")

    student = Student(email="course_guard@example.com", hashed_password="x", full_name="Guard QA")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    subj = Subject(student_id=student.id, name="Algorithms", description="Test")
    mem_session.add(subj)
    mem_session.commit()
    mem_session.refresh(subj)

    u1 = Unit(subject_id=subj.id, title="Unit 1", order=1)
    u2 = Unit(subject_id=subj.id, title="Unit 2", order=2)
    mem_session.add(u1)
    mem_session.add(u2)
    mem_session.commit()
    mem_session.refresh(u1)
    mem_session.refresh(u2)

    t1 = Topic(unit_id=u1.id, title="Greedy", order=1)
    t2 = Topic(unit_id=u2.id, title="DP", order=1)
    mem_session.add(t1)
    mem_session.add(t2)
    mem_session.commit()

    # Entire-course study guide blocked
    req = StudyGuideCreateRequest(
        subject_id=subj.id,
        material_type="learn_guide",
        scope=GenerationScopeInput(scope_type="subject"),
    )
    with pytest.raises(HTTPException) as exc_sg:
        asyncio.run(StudyGuideService.create_and_generate(mem_session, student, req))
    assert exc_sg.value.status_code == 400
    assert "Entire-course live generation is disabled" in exc_sg.value.detail

    # Entire-course visual revision pack blocked
    vis_req = VisualRevisionGenerateRequest(
        subject_id=subj.id,
        scope_type="subject",
    )
    with pytest.raises(HTTPException) as exc_vr:
        asyncio.run(VisualRevisionService.generate_visual_revision(mem_session, student.id, vis_req))
    assert exc_vr.value.status_code == 400
    assert "Entire-course visual revision packs are disabled" in exc_vr.value.detail


def test_ai_status_identifies_restricted_dev_live_and_mock(monkeypatch):
    from app.main import ai_status

    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "dummy-offline-test-key")
    monkeypatch.setattr(settings, "GROQ_ENABLED", False)
    monkeypatch.setattr(settings, "OPENROUTER_ENABLED", False)

    live_res = ai_status()
    assert live_res["mode"] == "restricted_dev_live"
    assert live_res["is_mock"] is False
    assert live_res["live_generation_permitted"] is True
    assert live_res["provider"] == "gemini"

    monkeypatch.setattr(settings, "AI_MODE", "mock")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "mock")
    mock_res = ai_status()
    assert mock_res["mode"] == "mock"
    assert mock_res["is_mock"] is True
    assert mock_res["live_generation_permitted"] is False


def test_restricted_learn_notes_only_blocks_other_live_tasks(monkeypatch):
    from app.services.ai.errors import AIUnavailableError

    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    monkeypatch.setattr(settings, "AI_RESTRICTED_LEARN_NOTES_ONLY", True)
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "dummy-offline-test-key")
    monkeypatch.setattr(settings, "GROQ_ENABLED", False)
    monkeypatch.setattr(settings, "OPENROUTER_ENABLED", False)

    # Learn and Notes are permitted
    for allowed_task in (EducationalTaskCategory.DETAILED_EXPLANATION, EducationalTaskCategory.NOTES_GENERATION):
        ctx = AIOperationContext(
            operation_id=f"allowed-{allowed_task.value}",
            task=allowed_task,
            execution_mode="restricted_dev_live",
            is_interactive=True,
        )
        eligible, _ = AIExecutionController._resolve_candidates_with_diagnostics(ctx)
        assert eligible == [("gemini", "gemini-3.5-flash-lite")]

    # Other workflows are blocked
    for blocked_task in (
        EducationalTaskCategory.VISUAL_REVISION_GENERATION,
        EducationalTaskCategory.QUESTION_GENERATION,
        EducationalTaskCategory.PYQ_EXTRACTION,
    ):
        ctx = AIOperationContext(
            operation_id=f"blocked-{blocked_task.value}",
            task=blocked_task,
            execution_mode="restricted_dev_live",
            is_interactive=True,
        )
        with pytest.raises(AIUnavailableError):
            AIExecutionController._resolve_candidates_with_diagnostics(ctx)
