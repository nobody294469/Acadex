"""Phase 10C.3C Security, Ownership, Lease, Storage & Production-Config Regression Tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import tempfile
import pytest
from fastapi import HTTPException
from sqlmodel import Session, select

from app.core.config import Settings
from app.core.security import create_access_token, decode_access_token
from app.models.ai_usage import AIOperation, AIQuotaReservation
from app.models.pyq import PYQPaper
from app.models.student import Student
from app.models.subject import Subject
from app.services.ai.errors import AIRateLimitError
from app.services.ai.execution_controller import (
    AIExecutionController,
    _ACTIVE_OPERATION_IDS,
    _ACTIVE_OP_LOCK,
)
from app.services.ai.quota_manager import AIQuotaManager, _ACTIVE_RESERVATIONS
from app.services.ai.types import AIOperationContext, EducationalTaskCategory
from app.services.pyq_service import PYQService
from app.services.storage import LocalStorageBackend


def test_jwt_tampering_expiration_and_production_secret_validation():
    tok = create_access_token({"sub": "111"})
    assert decode_access_token(tok)["sub"] == "111"
    assert decode_access_token(tok + "tamper") is None

    expired = create_access_token({"sub": "111"}, expires_delta=timedelta(minutes=-5))
    assert decode_access_token(expired) is None

    with pytest.raises(ValueError):
        Settings(ENVIRONMENT="production", SECRET_KEY="study-platform-dev-secret-key-local-only-minimum-32-chars")

    with pytest.raises(ValueError):
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="a" * 48,
            AI_MODE="live",
            GEMINI_API_KEY=None,
            GROQ_API_KEY=None,
            OPENROUTER_API_KEY=None,
        )


def test_storage_path_traversal_blocked():
    with tempfile.TemporaryDirectory() as tmp:
        st = LocalStorageBackend(base_dir=tmp)
        saved = st.save_file(1, 2, "../../escape.txt", b"safe-content")
        assert str(st.base_dir.resolve()) in str(saved)
        assert st.get_file(str(st.base_dir.parent / "outside.txt")) is None
        assert st.delete_file(str(st.base_dir.parent / "outside.txt")) is False
        with pytest.raises(ValueError):
            st.save_file(1, 2, "bad\x00name.txt", b"x")


def test_active_reservation_and_operation_lease_prevents_premature_expiry(session: Session):
    s1 = Student(id=1, full_name="S1", email="s1@example.com", hashed_password="x")
    session.add(s1)
    session.commit()

    res = AIQuotaManager.reserve_quota(
        session, student_id=1, provider_id="gemini", model_id="gemini-3.5-flash-lite",
        task_category="pyq_extraction", estimated_tokens=1000, timeout_seconds=300
    )
    assert res.reservation_id in _ACTIVE_RESERVATIONS

    # Simulate slow request past expires_at while lease is still active
    res.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    session.add(res)
    session.commit()

    reclaimed = AIQuotaManager.cleanup_expired_reservations(session)
    assert reclaimed == 0
    session.refresh(res)
    assert res.status == "active"

    # Uncertain consumption preserves 24h window and clears active lease
    AIQuotaManager.record_uncertain_consumption(session, res.reservation_id, 1000)
    assert res.reservation_id not in _ACTIVE_RESERVATIONS
    session.refresh(res)
    assert res.status == "uncertain_consumed"

    # Active in-process operation blocks duplicate concurrent dispatch even if >5m old
    op = AIOperation(
        operation_id="slow-op-1",
        idempotency_key="dup-key-1",
        student_id=1,
        task_category=EducationalTaskCategory.PYQ_EXTRACTION.value,
        execution_mode="mock",
        status="in_progress",
        token_budget=1000,
        created_at=datetime.now(timezone.utc) - timedelta(minutes=10),
    )
    session.add(op)
    session.commit()
    with _ACTIVE_OP_LOCK:
        _ACTIVE_OPERATION_IDS.add("slow-op-1")
    try:
        ctx = AIOperationContext(
            operation_id="slow-op-2",
            idempotency_key="dup-key-1",
            student_id=1,
            task=EducationalTaskCategory.PYQ_EXTRACTION,
            output_token_budget=1000,
        )
        with pytest.raises(AIRateLimitError):
            import asyncio
            asyncio.run(AIExecutionController.execute_text(ctx, "sys", "usr", session=session))
    finally:
        with _ACTIVE_OP_LOCK:
            _ACTIVE_OPERATION_IDS.discard("slow-op-1")


def test_cross_student_isolation_consumes_zero_ai_ops(session: Session):
    s1 = Student(id=1, full_name="S1", email="s1@example.com", hashed_password="x")
    s2 = Student(id=2, full_name="S2", email="s2@example.com", hashed_password="x")
    session.add(s1)
    session.add(s2)
    session.commit()

    subj = Subject(student_id=1, name="DAA", course_code="MM1001B")
    session.add(subj)
    session.commit()
    session.refresh(subj)

    paper = PYQPaper(student_id=1, subject_id=subj.id, title="Private Paper")
    session.add(paper)
    session.commit()
    session.refresh(paper)

    ops_before = len(session.exec(select(AIOperation)).all())
    with pytest.raises(HTTPException) as exc:
        PYQService.get_paper_detail(session, paper.id, student_id=2)
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc2:
        PYQService.delete_paper(session, paper.id, student_id=2)
    assert exc2.value.status_code == 403
    ops_after = len(session.exec(select(AIOperation)).all())
    assert ops_after == ops_before
