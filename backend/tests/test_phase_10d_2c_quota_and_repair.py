import asyncio
import uuid
import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, patch
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.models.ai_usage import AIOperation
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
import json
from fastapi import HTTPException
from app.schemas.test import QuestionType
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.errors import AIRateLimitError
from app.services.question_generator_service import QuestionGeneratorService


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


def test_mock_operations_do_not_consume_live_quota(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 5)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 10)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 20000)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)

    student = Student(email="sep_qa@example.com", hashed_password="x", full_name="Sep QA")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    now = datetime.now(timezone.utc)
    # Add 17 mock operations and 2 failed live operations
    for i in range(17):
        mem_session.add(
            AIOperation(
                operation_id=str(uuid.uuid4()),
                student_id=student.id,
                task_category="notes_generation",
                execution_mode="mock",
                status="completed",
                total_tokens=200,
                created_at=now - timedelta(minutes=10 + i),
            )
        )
    for _ in range(2):
        mem_session.add(
            AIOperation(
                operation_id=str(uuid.uuid4()),
                student_id=student.id,
                task_category="notes_generation",
                execution_mode="restricted_dev_live",
                status="failed",
                total_tokens=0,
                created_at=now - timedelta(minutes=5),
            )
        )
    mem_session.commit()

    snap = AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)
    assert snap["hourly_used"] == 0
    assert snap["daily_ops_used"] == 0
    assert snap["daily_tokens_used"] == 0
    assert snap["accounting_scope"] == "live_only"

    ok, msg = AIQuotaManager.check_student_quota(mem_session, student.id, estimated_tokens=2000)
    assert ok is True, msg


def test_rolling_window_reset_time_accuracy(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 2)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 10)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 20000)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)

    student = Student(email="reset_qa@example.com", hashed_password="x", full_name="Reset QA")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    now = datetime.now(timezone.utc)
    # Oldest live op was 40 minutes ago -> hourly slot resets in ~20m (NOT 24 hours!)
    for mins_ago in (40, 10):
        mem_session.add(
            AIOperation(
                operation_id=str(uuid.uuid4()),
                student_id=student.id,
                task_category="detailed_explanation",
                execution_mode="restricted_dev_live",
                status="completed",
                total_tokens=500,
                created_at=now - timedelta(minutes=mins_ago),
            )
        )
    mem_session.commit()

    ok, msg = AIQuotaManager.check_student_quota(mem_session, student.id, estimated_tokens=500)
    assert ok is False
    assert "Hourly generation limit reached" in msg
    assert "24 hours" not in msg
    assert "m (" in msg


def test_question_generation_terminates_immediately_on_quota_error(mem_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")

    student = Student(email="qgen_qa@example.com", hashed_password="x", full_name="QGen QA")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    subj = Subject(student_id=student.id, name="Embedded Systems", description="Test")
    mem_session.add(subj)
    mem_session.commit()
    mem_session.refresh(subj)

    u1 = Unit(subject_id=subj.id, title="Unit IV", order=1)
    mem_session.add(u1)
    mem_session.commit()
    mem_session.refresh(u1)

    t1 = Topic(unit_id=u1.id, title="ARM Cortex", order=1)
    mem_session.add(t1)
    mem_session.commit()
    mem_session.refresh(t1)

    plan_json = json.dumps({
        "total_questions": 1,
        "total_marks": 10,
        "eligible_unit_ids": [u1.id],
        "selected_topic_ids": [t1.id],
        "by_question_type": [{"question_type": "long_answer", "question_count": 1, "marks_per_question": 10, "total_marks": 10, "unit_allocations": []}],
        "by_unit": [{"unit_id": u1.id, "unit_title": u1.title, "unit_order": 1, "total_questions": 1, "total_marks": 10, "type_breakdown": []}],
        "planned_slots": [{"slot_index": 1, "question_type": "long_answer", "unit_id": u1.id, "unit_title": u1.title, "topic_id": t1.id, "topic_title": t1.title, "marks": 10, "difficulty": "medium"}],
    })
    test_obj = Test(
        student_id=student.id,
        subject_id=subj.id,
        title="60-mark Test",
        difficulty="medium",
        time_limit_mins=60,
        total_questions=1,
        total_marks=10,
        configuration_json='{}',
        distribution_plan_json=plan_json,
        scope="unit",
        scope_type="unit",
        scope_unit_ids_json=f"[{u1.id}]",
        scope_topic_ids_json=f"[{t1.id}]",
    )
    mem_session.add(test_obj)
    mem_session.commit()
    mem_session.refresh(test_obj)

    mock_llm = AsyncMock()
    mock_llm.generate_structured_with_meta.side_effect = AIRateLimitError("Daily generation limit reached (10 operations/day).")

    with patch("app.services.question_generator_service.get_llm_client", return_value=mock_llm):
        with pytest.raises(HTTPException) as exc:
            asyncio.run(
                QuestionGeneratorService.generate_test_questions(
                    session=mem_session,
                    test_id=test_obj.id,
                    student_id=student.id,
                )
            )
    assert "repair attempts" not in exc.value.detail
    assert "Daily generation limit reached" in exc.value.detail
    # Must terminate on the first error without 3 repair attempts
    assert mock_llm.generate_structured_with_meta.call_count == 1
