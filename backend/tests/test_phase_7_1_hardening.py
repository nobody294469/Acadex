"""Phase 7.1 Stability, Data Integrity, and Security Hardening Tests.

Verifies:
1. Deterministic database path resolution:
   - Relative SQLite URLs are resolved to absolute paths anchored to BACKEND_DIR.
   - Database path resolution is independent of the current working directory.
   - Absolute SQLite URLs are preserved intact.
   - In-memory SQLite URLs (sqlite:///:memory:) are preserved intact.
   - Non-SQLite URLs (e.g. postgresql) are preserved intact.
2. Authentication security hardening:
   - Production environment rejects default development secret keys.
   - Production environment rejects known placeholder secret keys.
   - Production environment rejects secrets shorter than 32 characters.
   - Production environment accepts strong 32+ character secret keys.
   - Development environment allows safe default development key.
3. Reliable mistake synchronization:
   - Synchronizing mistakes for an attempt is idempotent and never creates duplicate records.
   - Database failures during synchronization trigger transaction rollback without corrupting state.
   - Evaluation results accurately report mistakes_synced=False when records are missing/unsynced.
   - The evaluate endpoint handles mistake synchronization failure gracefully, returning
     partial success with mistakes_synced=False and actionable error instructions without losing results.
"""

import os
import pytest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timezone
from pydantic import ValidationError
from sqlmodel import Session, select
from fastapi.testclient import TestClient

from app.core.config import Settings, resolve_database_url, BACKEND_DIR
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test

# Prevent pytest from treating SQLModel Test as a Test class
Test.__test__ = False
from app.models.question import Question
from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.models.mistake import Mistake
from app.services.mistake_service import MistakeService
from app.services.evaluation_service import get_attempt_results
from app.schemas.evaluation import EvaluationResultRead


# ==============================================================================
# 1. DATABASE PATH RESOLUTION TESTS
# ==============================================================================

def test_path_resolution_relative_anchors_to_backend_dir():
    """Relative sqlite URLs should resolve to BACKEND_DIR / filename."""
    url = "sqlite:///./study.db"
    resolved = resolve_database_url(url)
    expected_path = (BACKEND_DIR / "study.db").resolve()
    assert resolved == f"sqlite:///{expected_path.as_posix()}"


def test_path_resolution_bare_filename_anchors_to_backend_dir():
    """sqlite:///study.db should also resolve to BACKEND_DIR / study.db."""
    url = "sqlite:///study.db"
    resolved = resolve_database_url(url)
    expected_path = (BACKEND_DIR / "study.db").resolve()
    assert resolved == f"sqlite:///{expected_path.as_posix()}"


def test_path_resolution_independent_of_cwd(tmp_path):
    """Database path resolution must not change even when os.getcwd() changes."""
    original_cwd = os.getcwd()
    try:
        os.chdir(tmp_path)
        url = "sqlite:///./study.db"
        resolved = resolve_database_url(url)
        expected_path = (BACKEND_DIR / "study.db").resolve()
        assert resolved == f"sqlite:///{expected_path.as_posix()}"
    finally:
        os.chdir(original_cwd)


def test_path_resolution_absolute_path_preserved():
    """Absolute SQLite paths must be preserved without alteration."""
    abs_url = "sqlite:///C:/data/custom/test.db"
    resolved = resolve_database_url(abs_url)
    assert resolved == abs_url


def test_path_resolution_memory_sqlite_preserved():
    """In-memory SQLite URLs must not be modified."""
    mem_url = "sqlite:///:memory:"
    assert resolve_database_url(mem_url) == mem_url


def test_path_resolution_postgresql_preserved():
    """PostgreSQL URLs must not be modified."""
    pg_url = "postgresql+asyncpg://user:pass@localhost:5432/studydb"
    assert resolve_database_url(pg_url) == pg_url


# ==============================================================================
# 2. AUTHENTICATION SECURITY HARDENING TESTS
# ==============================================================================

def test_security_production_rejects_default_dev_secret():
    """Production mode must reject the default development secret key."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="study-platform-dev-secret-key-local-only-minimum-32-chars",
        )
    assert "Insecure default or placeholder SECRET_KEY" in str(exc_info.value)


def test_security_production_rejects_insecure_placeholder():
    """Production mode must reject known placeholder secret keys."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="your-secret-key-change-in-production-long-random-string",
        )
    assert "Insecure default or placeholder SECRET_KEY" in str(exc_info.value)


def test_security_production_rejects_short_secret():
    """Production mode must reject secret keys shorter than 32 characters."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            ENVIRONMENT="production",
            SECRET_KEY="short-secret-key-12345",
        )
    assert "at least 32 characters" in str(exc_info.value)


def test_security_production_accepts_strong_secret():
    """Production mode must accept a strong, 32+ character secret key."""
    strong_secret = "f4c28a9b71e3d5089c10a4e76b2518f9c314092b7e510842e61a9bc38d014ef7"
    cfg = Settings(
        ENVIRONMENT="production",
        SECRET_KEY=strong_secret,
    )
    assert cfg.ENVIRONMENT == "production"
    assert cfg.SECRET_KEY == strong_secret


def test_security_development_accepts_default_dev_secret():
    """Development and testing modes allow the default development key."""
    cfg = Settings(
        ENVIRONMENT="development",
    )
    assert cfg.ENVIRONMENT == "development"
    assert len(cfg.SECRET_KEY) >= 32


# ==============================================================================
# 3. RELIABLE MISTAKE SYNCHRONIZATION TESTS
# ==============================================================================

def _setup_attempt_with_mistake(session: Session):
    """Helper creating a student, subject, topic, test, attempt, and incorrect question."""
    student = Student(
        email=f"harden_test_{datetime.now().timestamp()}@college.edu",
        full_name="Hardening Student",
        hashed_password="hash"
    )
    session.add(student)
    session.commit()
    session.refresh(student)

    subject = Subject(
        name="Operating Systems",
        description="OS Concepts",
        student_id=student.id,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )
    session.add(subject)
    session.commit()
    session.refresh(subject)

    unit = Unit(subject_id=subject.id, title="Memory Management", order=1)
    session.add(unit)
    session.commit()
    session.refresh(unit)

    topic = Topic(unit_id=unit.id, title="Virtual Memory & Paging", order=1)
    session.add(topic)
    session.commit()
    session.refresh(topic)

    test = Test(
        subject_id=subject.id,
        title="OS Unit Test",
        scope="unit",
        difficulty="medium",
        time_limit_mins=30,
        total_questions=1,
        total_marks=5,
        configuration_json="{}",
        distribution_plan_json="{}",
        status="generated",
        generation_status="completed",
        student_id=student.id,
        created_at=datetime.now(timezone.utc)
    )
    session.add(test)
    session.commit()
    session.refresh(test)

    q = Question(
        test_id=test.id,
        unit_id=unit.id,
        primary_topic_id=topic.id,
        slot_index=1,
        question_text="What is page thrashing?",
        question_type="short_answer",
        difficulty="medium",
        marks=5,
        correct_answer="Excessive paging activity degrading CPU throughput",
        explanation="Page thrashing occurs when the working set exceeds physical memory."
    )
    session.add(q)
    session.commit()
    session.refresh(q)

    now = datetime.now(timezone.utc)
    attempt = ExamAttempt(
        test_id=test.id,
        student_id=student.id,
        status="submitted",
        evaluation_status="completed",
        started_at=now,
        submitted_at=now,
        time_limit_seconds=1800,
        accumulated_paused_seconds=0,
        created_at=now,
        updated_at=now
    )
    session.add(attempt)
    session.commit()
    session.refresh(attempt)

    eval_result = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=5,
        obtained_marks=1.0,
        percentage=20.0,
        total_questions=1,
        answered_questions=1,
        evaluated_at=now,
        created_at=now,
        updated_at=now
    )
    session.add(eval_result)
    session.commit()
    session.refresh(eval_result)

    q_eval = QuestionEvaluation(
        evaluation_result_id=eval_result.id,
        attempt_id=attempt.id,
        question_id=q.id,
        awarded_marks=1.0,
        max_marks=5,
        outcome="incorrect",
        evaluator_type="ai_semantic_short",
        student_answer="When the computer is slow.",
        feedback="Incomplete explanation of thrashing and page faults.",
        created_at=now,
        updated_at=now
    )
    session.add(q_eval)
    session.commit()
    session.refresh(q_eval)

    return student, subject, topic, test, attempt, q, eval_result, q_eval


def test_mistake_sync_idempotency_and_no_duplicates(session: Session):
    """Synchronizing mistakes twice must not create duplicate records."""
    student, subject, topic, test, attempt, q, eval_result, q_eval = _setup_attempt_with_mistake(session)

    # First sync
    res1 = MistakeService.sync_mistakes_for_attempt(
        session=session,
        attempt_id=attempt.id,
        student_id=student.id
    )
    assert res1.synced_mistakes_count == 1

    mistakes_1 = session.exec(select(Mistake).where(Mistake.student_id == student.id)).all()
    assert len(mistakes_1) == 1
    first_mistake_id = mistakes_1[0].id

    # Second sync (idempotent repeat)
    res2 = MistakeService.sync_mistakes_for_attempt(
        session=session,
        attempt_id=attempt.id,
        student_id=student.id
    )
    assert res2.synced_mistakes_count == 1

    mistakes_2 = session.exec(select(Mistake).where(Mistake.student_id == student.id)).all()
    assert len(mistakes_2) == 1
    assert mistakes_2[0].id == first_mistake_id


def test_mistake_sync_atomic_rollback_on_database_error(session: Session):
    """When a database error occurs during sync, transaction must rollback and re-raise."""
    student, subject, topic, test, attempt, q, eval_result, q_eval = _setup_attempt_with_mistake(session)

    with patch.object(session, "commit", side_effect=RuntimeError("Simulated DB connection drop")):
        with pytest.raises(RuntimeError, match="Simulated DB connection drop"):
            MistakeService.sync_mistakes_for_attempt(
                session=session,
                attempt_id=attempt.id,
                student_id=student.id
            )

    # Confirm no partially committed corrupted records remain
    mistakes = session.exec(select(Mistake).where(Mistake.student_id == student.id)).all()
    assert len(mistakes) == 0


def test_evaluation_result_reports_mistakes_synced_state(session: Session):
    """get_attempt_results dynamically checks whether non-correct questions have synced mistakes."""
    student, subject, topic, test, attempt, q, eval_result, q_eval = _setup_attempt_with_mistake(session)

    # Before mistake sync is executed
    res_before = get_attempt_results(session=session, attempt_id=attempt.id, student_id=student.id)
    assert res_before.mistakes_synced is False

    # After mistake sync
    MistakeService.sync_mistakes_for_attempt(session=session, attempt_id=attempt.id, student_id=student.id)

    res_after = get_attempt_results(session=session, attempt_id=attempt.id, student_id=student.id)
    assert res_after.mistakes_synced is True


def test_evaluate_endpoint_handles_sync_failure_gracefully(client: TestClient, session: Session):
    """If mistake sync throws an error during evaluation, the endpoint returns results with mistakes_synced=False."""
    student, subject, topic, test, attempt, q, eval_result, q_eval = _setup_attempt_with_mistake(session)

    from app.services.auth_service import get_current_student
    from app.main import app

    app.dependency_overrides[get_current_student] = lambda: student
    try:
        with patch("app.services.mistake_service.MistakeService.sync_mistakes_for_attempt", side_effect=Exception("Disk full")):
            resp = client.post(f"/api/attempts/{attempt.id}/evaluate")
            assert resp.status_code == 200
            data = resp.json()
            assert data["mistakes_synced"] is False
            assert "mistake synchronization encountered an error" in data["error_message"]
            assert f"/attempts/{attempt.id}/mistakes/sync" in data["error_message"]
    finally:
        app.dependency_overrides.pop(get_current_student, None)
