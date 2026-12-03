import uuid
import pytest
from datetime import datetime, timezone, timedelta
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.models.ai_usage import AIOperation
from app.models.student import Student
from app.services.ai.quota_manager import AIQuotaManager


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


def test_pre_dispatch_failures_and_cancellations_do_not_consume_live_quota(
    mem_session: Session, monkeypatch
):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 5)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 10)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 20000)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)

    student = Student(email="pre_dispatch@example.com", hashed_password="x", full_name="Pre Dispatch")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    now = datetime.now(timezone.utc)
    for status in ("failed", "cancelled", "rejected"):
        mem_session.add(
            AIOperation(
                operation_id=str(uuid.uuid4()),
                student_id=student.id,
                task_category="notes_generation",
                execution_mode="restricted_dev_live",
                status=status,
                actual_calls_count=0,
                unknown_tokens_count=0,
                total_tokens=0,
                created_at=now - timedelta(minutes=5),
            )
        )
    mem_session.commit()

    snap = AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)
    assert snap["hourly_used"] == 0
    assert snap["daily_ops_used"] == 0
    assert snap["daily_tokens_used"] == 0


def test_post_dispatch_failures_cancellations_and_uncertain_ops_consume_live_quota(
    mem_session: Session, monkeypatch
):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 5)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 10)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 20000)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)

    student = Student(email="post_dispatch@example.com", hashed_password="x", full_name="Post Dispatch")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    now = datetime.now(timezone.utc)
    # 1. Post-dispatch failed op (1 call made, 400 tokens)
    mem_session.add(
        AIOperation(
            operation_id=str(uuid.uuid4()),
            student_id=student.id,
            task_category="notes_generation",
            execution_mode="restricted_dev_live",
            status="failed",
            actual_calls_count=1,
            unknown_tokens_count=0,
            total_tokens=400,
            created_at=now - timedelta(minutes=10),
        )
    )
    # 2. Post-dispatch cancelled op (1 call made, 250 tokens)
    mem_session.add(
        AIOperation(
            operation_id=str(uuid.uuid4()),
            student_id=student.id,
            task_category="question_generation",
            execution_mode="restricted_dev_live",
            status="cancelled",
            actual_calls_count=1,
            unknown_tokens_count=0,
            total_tokens=250,
            created_at=now - timedelta(minutes=8),
        )
    )
    # 3. Uncertain consumption op (network error after dispatch)
    mem_session.add(
        AIOperation(
            operation_id=str(uuid.uuid4()),
            student_id=student.id,
            task_category="visual_revision",
            execution_mode="restricted_dev_live",
            status="uncertain_consumed",
            actual_calls_count=0,
            unknown_tokens_count=1,
            total_tokens=0,
            created_at=now - timedelta(minutes=6),
        )
    )
    mem_session.commit()

    snap = AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)
    assert snap["hourly_used"] == 3
    assert snap["daily_ops_used"] == 3
    assert snap["daily_tokens_used"] == 650


def test_student_45_exact_mock_pattern_consumes_zero_live_quota(
    mem_session: Session, monkeypatch
):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 5)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 10)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 20000)

    student = Student(email="student45_like@example.com", hashed_password="x", full_name="Student 45 Pattern")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    now = datetime.now(timezone.utc)
    for i in range(17):
        mem_session.add(
            AIOperation(
                operation_id=str(uuid.uuid4()),
                student_id=student.id,
                task_category="notes_generation",
                execution_mode="mock",
                status="completed",
                actual_calls_count=1,
                total_tokens=500,
                created_at=now - timedelta(minutes=20 + i),
            )
        )
    mem_session.add(
        AIOperation(
            operation_id=str(uuid.uuid4()),
            student_id=student.id,
            task_category="question_generation",
            execution_mode="mock",
            status="failed",
            actual_calls_count=1,
            total_tokens=300,
            created_at=now - timedelta(minutes=15),
        )
    )
    mem_session.commit()

    snap = AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)
    assert snap["hourly_used"] == 0
    assert snap["daily_ops_used"] == 0
    assert snap["daily_tokens_used"] == 0
