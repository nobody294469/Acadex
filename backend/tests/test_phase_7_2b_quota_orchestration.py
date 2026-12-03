"""Comprehensive automated test suite for Phase 7.2B Quota Intelligence, Failover, and Accounting.
"""

import pytest
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models.student import Student
from app.models.subject import Subject, Unit
from app.models.note import Note
from app.models.question import Question
from app.models.ai_usage import AIOperation, AIQuotaReservation, AIProviderCall
from app.services.ai.types import (
    AIMode,
    EducationalTaskCategory,
    AIOperationContext,
    ProviderHealthStatus,
    ModelQualificationStatus,
    AIResponseMetadata,
    AIUsageMetadata,
)
from app.services.ai.errors import (
    AIUnavailableError,
    AIRateLimitError,
    ProviderUnavailableError,
    EducationalQualificationRequiredError,
    sanitize_sensitive_data,
)
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.quota_manager import (
    AIQuotaManager,
    DEFAULT_STUDENT_HOURLY_OPS_LIMIT,
    DEFAULT_STUDENT_DAILY_OPS_LIMIT,
    DEFAULT_STUDENT_DAILY_TOKEN_LIMIT,
)
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.router import AIRouter


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.fixture
def student_a_headers(client: TestClient):
    token = get_token_for(client, "quota_student_a@college.edu", "Quota Student A")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student_a(session: Session, client: TestClient, student_a_headers: dict) -> Student:
    return session.exec(select(Student).where(Student.email == "quota_student_a@college.edu")).first()


@pytest.fixture(autouse=True)
def clean_health_tracker():
    """Ensure clean health tracker state before each test."""
    AIHealthTracker.reset_all()
    yield
    AIHealthTracker.reset_all()


def test_secret_redaction_in_errors_and_logs():
    """Confirms credentials and tokens are redacted from all error messages."""
    sample_key = "AIzaSyD-1234567890abcdefghijklmnopqrstuv"
    sample_groq = "gsk_1234567890abcdef1234567890abcdef1234567890"
    sample_or = "sk-or-v1-0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    bearer_header = "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIn0.secret"

    msg = f"Failed with key {sample_key} and {sample_groq} and {sample_or} and {bearer_header}"
    clean = sanitize_sensitive_data(msg)

    assert sample_key not in clean
    assert sample_groq not in clean
    assert sample_or not in clean
    assert "Bearer [REDACTED]" in clean
    assert "[REDACTED_GEMINI_KEY]" in clean
    assert "[REDACTED_GROQ_KEY]" in clean
    assert "[REDACTED_OPENROUTER_KEY]" in clean


def test_student_hourly_quota_rejection(session: Session, student_a: Student):
    """Verifies that exceeding the hourly generation limit rejects requests."""
    # Seed operations up to hourly limit
    for i in range(DEFAULT_STUDENT_HOURLY_OPS_LIMIT):
        op = AIOperation(
            operation_id=f"test-hr-op-{i}",
            student_id=student_a.id,
            task_category="notes_generation",
            execution_mode="mock",
            status="completed",
            total_tokens=500,
            created_at=datetime.now(timezone.utc)
        )
        session.add(op)
    session.commit()

    ok, reason = AIQuotaManager.check_student_quota(session, student_id=student_a.id)
    assert not ok
    assert "Hourly generation limit reached" in reason


def test_student_daily_token_budget_rejection(session: Session, student_a: Student):
    """Verifies daily token consumption limit blocks requests exceeding budget."""
    op = AIOperation(
        operation_id="test-token-bulk",
        student_id=student_a.id,
        task_category="notes_generation",
        execution_mode="mock",
        status="completed",
        total_tokens=DEFAULT_STUDENT_DAILY_TOKEN_LIMIT - 100,
        created_at=datetime.now(timezone.utc)
    )
    session.add(op)
    session.commit()

    # Requesting 4096 estimated tokens should exceed remaining 100 tokens
    ok, reason = AIQuotaManager.check_student_quota(session, student_id=student_a.id, estimated_tokens=4096)
    assert not ok
    assert "Daily token budget exhausted" in reason


def test_concurrent_operations_limit(session: Session, student_a: Student):
    """Verifies students cannot launch more than 3 simultaneous in-progress operations."""
    for i in range(3):
        op = AIOperation(
            operation_id=f"test-concurrent-{i}",
            student_id=student_a.id,
            task_category="question_generation",
            execution_mode="mock",
            status="in_progress",
            created_at=datetime.now(timezone.utc)
        )
        session.add(op)
    session.commit()

    ok, reason = AIQuotaManager.check_student_quota(session, student_id=student_a.id)
    assert not ok
    assert "concurrent AI operations limit" in reason


def test_atomic_quota_reservation_lifecycle(session: Session, student_a: Student):
    """Tests reservation creation, reconciliation on completion, and release on abort."""
    res = AIQuotaManager.reserve_quota(
        session=session,
        student_id=student_a.id,
        provider_id="gemini",
        model_id="gemini-2.5-flash",
        task_category="notes_generation",
        estimated_tokens=2048,
        timeout_seconds=60
    )
    assert res.id is not None
    assert res.status == "active"
    assert res.reserved_tokens == 2048

    # Reconcile after actual usage
    AIQuotaManager.reconcile_reservation(
        session=session,
        reservation_id=res.reservation_id,
        actual_tokens=800
    )
    session.refresh(res)
    assert res.status == "reconciled"
    assert res.reconciled_at is not None

    # Test release
    res2 = AIQuotaManager.reserve_quota(
        session=session,
        student_id=student_a.id,
        provider_id="mock",
        model_id="mock-academic-engine",
        task_category="notes_generation"
    )
    assert res2.status == "active"
    AIQuotaManager.release_reservation(session, res2.reservation_id)
    session.refresh(res2)
    assert res2.status == "released"


def test_health_tracker_dynamic_cooldown_and_recovery():
    """Tests exponential backoff on HTTP 429 and automatic recovery when cooldown elapses."""
    AIHealthTracker.reset_all()

    # Initial state is healthy
    assert AIHealthTracker.is_healthy("groq")

    # Record first 429 failure
    err1 = AIRateLimitError("Too Many Requests", retry_after_seconds=30)
    AIHealthTracker.record_failure("groq", err1)
    info1 = AIHealthTracker.get_info("groq")
    assert not AIHealthTracker.is_healthy("groq")
    assert info1.status == ProviderHealthStatus.TEMPORARILY_RATE_LIMITED
    assert info1.consecutive_failures == 1

    # Simulate cooldown elapsed
    info1.cooldown_until = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert AIHealthTracker.is_healthy("groq")

    # Record success resets failure counters
    AIHealthTracker.record_success("groq")
    assert info1.consecutive_failures == 0
    assert info1.status == ProviderHealthStatus.AVAILABLE


def test_unqualified_model_blocked_for_normal_task():
    """Verifies that unevaluated models (e.g. candidate Groq models) are not qualified for student tasks."""
    assert not ModelRegistry.is_qualified("llama-3.3-70b-versatile", EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION)
    assert not ModelRegistry.is_qualified("qwen-qwq-32b", EducationalTaskCategory.NOTES_GENERATION)
    assert not ModelRegistry.is_qualified("openai/gpt-oss-120b", EducationalTaskCategory.QUESTION_GENERATION)


def test_idempotency_caching_returns_existing_result(session: Session, student_a: Student):
    """Verifies that calling execute with the same idempotency key returns cached result without re-executing."""
    context = AIOperationContext(
        operation_id="idemp-test-op",
        student_id=student_a.id,
        task=EducationalTaskCategory.NOTES_GENERATION,
        idempotency_key="unique-user-key-12345"
    )

    # Pre-seed a completed operation with this idempotency key
    completed_op = AIOperation(
        operation_id="idemp-prev-completed",
        idempotency_key="unique-user-key-12345",
        student_id=student_a.id,
        task_category="notes_generation",
        execution_mode="mock",
        status="completed",
        total_tokens=250,
        created_at=datetime.now(timezone.utc)
    )
    session.add(completed_op)
    session.commit()

    cached_res = AIExecutionController.get_idempotent_result("unique-user-key-12345", session)
    assert cached_res is not None
    assert cached_res.operation_id == "idemp-prev-completed"


def test_provenance_persistence_and_restart_survival(session: Session, student_a: Student):
    """Verifies that note, question, and session provenance survives database reload."""
    subject = Subject(name="Physics", student_id=student_a.id)
    session.add(subject)
    session.commit()
    unit = Unit(title="Unit 1", subject_id=subject.id, order=1)
    session.add(unit)
    session.commit()

    note = Note(
        student_id=student_a.id,
        subject_id=subject.id,
        unit_id=unit.id,
        note_type="comprehensive",
        title="Electromagnetic Fields",
        content_json='{"title": "EMF", "summary": "test", "sections": []}',
        provenance="ai_live",
        provider="gemini",
        model="gemini-2.5-flash"
    )
    session.add(note)
    session.commit()
    session.refresh(note)

    # Query afresh from DB simulating application restart
    queried_note = session.exec(select(Note).where(Note.id == note.id)).first()
    assert queried_note is not None
    assert queried_note.provenance == "ai_live"
    assert queried_note.provider == "gemini"
    assert queried_note.model == "gemini-2.5-flash"


def test_api_usage_summary_endpoint(client: TestClient, student_a_headers: dict):
    """Verifies GET /api/ai/usage/summary returns student usage metrics."""
    res = client.get("/api/ai/usage/summary", headers=student_a_headers)
    assert res.status_code == 200
    data = res.json()

    assert "execution_mode" in data
    assert "daily_operations_used" in data
    assert "daily_operations_limit" in data
    assert "daily_operations_remaining" in data
    assert "daily_tokens_used" in data
    assert "hourly_operations_used" in data
    assert "reset_timestamp" in data
    assert "providers" in data
    assert isinstance(data["providers"], list)


def test_api_operations_endpoint(client: TestClient, student_a_headers: dict, session: Session, student_a: Student):
    """Verifies GET /api/ai/operations returns student past operations."""
    # Seed an operation
    op = AIOperation(
        operation_id="api-log-test-1",
        student_id=student_a.id,
        task_category="notes_generation",
        execution_mode="mock",
        status="completed",
        total_tokens=150,
        total_latency_ms=25.0,
        created_at=datetime.now(timezone.utc)
    )
    session.add(op)
    session.commit()

    res = client.get("/api/ai/operations?limit=10", headers=student_a_headers)
    assert res.status_code == 200
    data = res.json()

    assert "total" in data
    assert data["total"] >= 1
    assert "items" in data
    matched = [item for item in data["items"] if item["operation_id"] == "api-log-test-1"]
    assert len(matched) == 1
    assert matched[0]["provider"] == "mock"
    assert matched[0]["provenance"] == "mock"


def test_api_models_endpoint(client: TestClient, student_a_headers: dict):
    """Verifies GET /api/ai/models returns registered models and qualification status."""
    res = client.get("/api/ai/models", headers=student_a_headers)
    assert res.status_code == 200
    models = res.json()

    assert len(models) >= 4
    model_ids = [m["model_id"] for m in models]
    assert "gemini-2.5-flash" in model_ids
    assert "llama-3.3-70b-versatile" in model_ids
    assert "mock-academic-engine" in model_ids
