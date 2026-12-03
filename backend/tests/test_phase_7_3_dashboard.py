import asyncio
import time
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.ai_usage import AIOperation, AIProviderCall
from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.models.progress import StudentActivity, TopicProgress, TopicLearningStatus
from app.models.question import Question
from app.models.revision import RevisionSession
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.schemas.note import StructuredNoteContent
from app.services.ai.errors import AIRateLimitError
from app.services.ai.router import AIRouter
from app.services.ai.types import EducationalTaskCategory
from app.services.progress_service import ProgressService


def _register_and_auth(client: TestClient, email: str, full_name: str = "Phase73 Student") -> tuple[dict, int]:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": full_name, "password": "Password123!"},
    )
    assert reg.status_code in (200, 201), reg.text
    student_id = reg.json()["student"]["id"]
    token = reg.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, student_id


def test_task_n_hard_per_request_token_budget_rejection(session: Session):
    """Task N regression: conservative input + output + reasoning > max_total_tokens rejects before dispatch."""
    student = Student(email="budget@test.edu", full_name="Budget Student", hashed_password="x")
    session.add(student)
    session.commit()
    session.refresh(student)

    # ~3300 chars -> ~1164 conservative input tokens + 400 output + margin > 1000 max_total_tokens
    long_prompt = "Explain operating system deadlock prevention and banker's algorithm. " * 50
    with pytest.raises(AIRateLimitError) as exc_info:
        asyncio.run(
            AIRouter.generate_structured(
                system_prompt="You are an academic evaluator.",
                user_prompt=long_prompt,
                response_schema=StructuredNoteContent,
                task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                student_id=student.id,
                max_tokens=400,
                max_total_tokens=1000,
                session=session,
            )
        )
    assert "Hard operation token budget would be exceeded" in str(exc_info.value)

    ops = session.exec(select(AIOperation).where(AIOperation.student_id == student.id)).all()
    assert len(ops) == 1
    assert ops[0].status == "failed"
    calls = session.exec(select(AIProviderCall).where(AIProviderCall.operation_id == ops[0].operation_id)).all()
    assert len(calls) == 0, "Rejected request must not dispatch or log provider calls"


def test_dashboard_empty_state_and_tenant_isolation(client: TestClient, session: Session):
    headers_a, id_a = _register_and_auth(client, "student_a@test.edu", "Student A")
    headers_b, id_b = _register_and_auth(client, "student_b@test.edu", "Student B")

    # Empty state for Student A
    res_a = client.get("/api/dashboard/overview", headers=headers_a)
    assert res_a.status_code == 200
    data_a = res_a.json()
    assert data_a["total_subjects"] == 0
    assert data_a["total_topics"] == 0
    assert data_a["overall_coverage_percentage"] == 0.0
    assert data_a["has_any_assessments"] is False
    assert data_a["overall_assessment_percentage"] is None
    assert data_a["recommendations"][0]["category"] == "onboarding"

    # Student A creates a subject + unit + topic
    subj = Subject(student_id=id_a, name="Algorithms", description="CS-201")
    session.add(subj)
    session.commit()
    session.refresh(subj)
    unit = Unit(subject_id=subj.id, title="Sorting", order=1)
    session.add(unit)
    session.commit()
    session.refresh(unit)
    topic = Topic(unit_id=unit.id, title="Merge Sort", order=1)
    session.add(topic)
    session.commit()
    session.refresh(topic)

    # Student B must still see 0 subjects and get 403 on Student A's topic/subject
    res_b = client.get("/api/dashboard/overview", headers=headers_b)
    assert res_b.status_code == 200
    assert res_b.json()["total_subjects"] == 0

    forbidden_toggle = client.post(
        f"/api/dashboard/topics/{topic.id}/studied",
        json={"studied": True},
        headers=headers_b,
    )
    assert forbidden_toggle.status_code == 403

    forbidden_subj = client.get(
        f"/api/dashboard/subjects/{subj.id}/progress",
        headers=headers_b,
    )
    assert forbidden_subj.status_code in (403, 404)


def test_activity_deduplication_pagination_and_derived_distinction(client: TestClient, session: Session):
    headers, student_id = _register_and_auth(client, "act_student@test.edu", "Activity Student")
    subj = Subject(student_id=student_id, name="Databases")
    session.add(subj)
    session.commit()
    session.refresh(subj)

    # Deduplication: two calls with same dedupe_key inside window produce 1 row
    a1 = ProgressService.record_activity(
        session=session,
        student_id=student_id,
        activity_type="topic_notes_opened",
        title="Opened Notes: Indexing",
        subject_id=subj.id,
        dedupe_key="note_open:1",
        dedupe_window_seconds=300,
    )
    a2 = ProgressService.record_activity(
        session=session,
        student_id=student_id,
        activity_type="topic_notes_opened",
        title="Opened Notes: Indexing",
        subject_id=subj.id,
        dedupe_key="note_open:1",
        dedupe_window_seconds=300,
    )
    assert a1.id == a2.id

    # Add legacy submitted ExamAttempt without StudentActivity -> should appear as source_origin="derived"
    legacy_test = Test(
        student_id=student_id,
        subject_id=subj.id,
        title="Legacy Midterm",
        scope="full_subject",
        difficulty="medium",
        time_limit_mins=30,
        total_questions=1,
        total_marks=10,
        configuration_json="{}",
        distribution_plan_json="{}",
    )
    session.add(legacy_test)
    session.commit()
    session.refresh(legacy_test)

    legacy_att = ExamAttempt(
        test_id=legacy_test.id,
        student_id=student_id,
        status="submitted",
        evaluation_status="completed",
        started_at=datetime.now(timezone.utc) - timedelta(hours=2),
        submitted_at=datetime.now(timezone.utc) - timedelta(hours=1),
        time_limit_seconds=1800,
    )
    session.add(legacy_att)
    session.commit()

    page1 = client.get("/api/dashboard/activity?limit=1&offset=0", headers=headers)
    assert page1.status_code == 200
    p1_data = page1.json()
    assert p1_data["total"] == 2
    assert p1_data["has_more"] is True
    assert len(p1_data["items"]) == 1
    assert p1_data["items"][0]["source_origin"] == "recorded"

    page2 = client.get("/api/dashboard/activity?limit=1&offset=1", headers=headers)
    assert page2.status_code == 200
    p2_data = page2.json()
    assert p2_data["has_more"] is False
    assert p2_data["items"][0]["source_origin"] == "derived"


def test_task_r_20_step_e2e_student_journey(client: TestClient, session: Session):
    """20-step offline E2E student journey across Dashboard, Learn, Notes, Exam, Weak Areas, and Revision."""
    # Step 1-2: Register & authenticate
    headers, student_id = _register_and_auth(client, "journey@test.edu", "Journey Student")

    # Step 3: Verify empty dashboard
    d0 = client.get("/api/dashboard/overview", headers=headers).json()
    assert d0["total_subjects"] == 0

    # Step 4: Create Subject, Unit, and 3 Topics
    subj_res = client.post(
        "/api/subjects",
        json={"name": "Operating Systems", "description": "CS-302"},
        headers=headers,
    )
    assert subj_res.status_code == 201
    subject_id = subj_res.json()["id"]

    unit_res = client.post(
        f"/api/subjects/{subject_id}/units",
        json={"title": "Process & Deadlock Management"},
        headers=headers,
    )
    assert unit_res.status_code == 201
    unit_id = unit_res.json()["id"]

    t1 = client.post(f"/api/units/{unit_id}/topics", json={"title": "Process States"}, headers=headers).json()["id"]
    t2 = client.post(f"/api/units/{unit_id}/topics", json={"title": "CPU Scheduling"}, headers=headers).json()["id"]
    t3 = client.post(f"/api/units/{unit_id}/topics", json={"title": "Deadlock Prevention"}, headers=headers).json()["id"]

    # Step 5: Mark Topic 1 as explicitly studied
    mark_res = client.post(
        f"/api/dashboard/topics/{t1}/studied",
        json={"studied": True},
        headers=headers,
    )
    assert mark_res.status_code == 200
    assert mark_res.json()["learning_status"] == TopicLearningStatus.EXPLICITLY_STUDIED

    # Step 6: Verify Subject coverage is 33.3% (1/3) and not assessed yet
    d1 = client.get("/api/dashboard/overview", headers=headers).json()
    assert d1["overall_coverage_percentage"] == 33.3
    assert d1["has_any_assessments"] is False
    assert d1["overall_assessment_percentage"] is None

    # Step 7: Learn Topic 2 (MockLLMClient)
    learn_res = client.post(
        f"/api/topics/{t2}/learn/explain",
        json={"mode": "simple"},
        headers=headers,
    )
    assert learn_res.status_code == 200

    # Step 8: Generate Notes on Topic 2
    note_res = client.post(
        "/api/notes/generate",
        json={"subject_id": subject_id, "unit_id": unit_id, "topic_id": t2, "note_type": "short"},
        headers=headers,
    )
    assert note_res.status_code == 200
    note_id = note_res.json()["id"]

    # Step 9: Open Note (records topic_notes_opened)
    get_note = client.get(f"/api/notes/{note_id}", headers=headers)
    assert get_note.status_code == 200

    # Step 10: Check Continue Learning points to Topic 2
    d2 = client.get("/api/dashboard/overview", headers=headers).json()
    assert d2["continue_learning"]["topic_id"] == t2

    # Step 11-14: Simulate evaluated Exam 1: Topic 1 (1/1 = 100%), Topic 3 (0/3 = 0% -> Weak!)
    test1 = Test(
        student_id=student_id,
        subject_id=subject_id,
        title="Unit 1 Quiz",
        scope="unit",
        difficulty="medium",
        time_limit_mins=20,
        total_questions=4,
        total_marks=40,
        configuration_json="{}",
        distribution_plan_json="{}",
    )
    session.add(test1)
    session.commit()
    session.refresh(test1)

    q_t1 = Question(test_id=test1.id, unit_id=unit_id, primary_topic_id=t1, question_type="mcq", difficulty="easy", marks=10, slot_index=0, question_text="Q1", correct_answer="A")
    q_t3_1 = Question(test_id=test1.id, unit_id=unit_id, primary_topic_id=t3, question_type="mcq", difficulty="medium", marks=10, slot_index=1, question_text="Q2", correct_answer="A")
    q_t3_2 = Question(test_id=test1.id, unit_id=unit_id, primary_topic_id=t3, question_type="mcq", difficulty="medium", marks=10, slot_index=2, question_text="Q3", correct_answer="A")
    q_t3_3 = Question(test_id=test1.id, unit_id=unit_id, primary_topic_id=t3, question_type="mcq", difficulty="medium", marks=10, slot_index=3, question_text="Q4", correct_answer="A")
    session.add_all([q_t1, q_t3_1, q_t3_2, q_t3_3])
    session.commit()

    att1 = ExamAttempt(
        test_id=test1.id,
        student_id=student_id,
        status="submitted",
        evaluation_status="completed",
        started_at=datetime.now(timezone.utc) - timedelta(minutes=20),
        submitted_at=datetime.now(timezone.utc) - timedelta(minutes=10),
        time_limit_seconds=1200,
    )
    session.add(att1)
    session.commit()
    session.refresh(att1)

    er1 = EvaluationResult(
        attempt_id=att1.id,
        test_id=test1.id,
        student_id=student_id,
        evaluation_status="completed",
        total_marks=40,
        obtained_marks=10.0,
        percentage=25.0,
        total_questions=4,
        answered_questions=4,
        evaluated_at=datetime.now(timezone.utc) - timedelta(minutes=10),
    )
    session.add(er1)
    session.commit()
    session.refresh(er1)

    session.add_all([
        QuestionEvaluation(evaluation_result_id=er1.id, attempt_id=att1.id, question_id=q_t1.id, awarded_marks=10.0, max_marks=10, outcome="correct", evaluator_type="deterministic_mcq"),
        QuestionEvaluation(evaluation_result_id=er1.id, attempt_id=att1.id, question_id=q_t3_1.id, awarded_marks=0.0, max_marks=10, outcome="incorrect", evaluator_type="deterministic_mcq"),
        QuestionEvaluation(evaluation_result_id=er1.id, attempt_id=att1.id, question_id=q_t3_2.id, awarded_marks=0.0, max_marks=10, outcome="incorrect", evaluator_type="deterministic_mcq"),
        QuestionEvaluation(evaluation_result_id=er1.id, attempt_id=att1.id, question_id=q_t3_3.id, awarded_marks=0.0, max_marks=10, outcome="incorrect", evaluator_type="deterministic_mcq"),
    ])
    session.commit()

    # Step 15: Verify Topic 3 is flagged weak and recommended for revision
    d3 = client.get("/api/dashboard/overview", headers=headers).json()
    assert d3["total_weak_topics"] == 1
    assert d3["weak_topics"][0]["topic_id"] == t3
    assert d3["weak_topics"][0]["revised_since_weak_eval"] is False
    assert any(r["category"] == "weak_topic_revision" and r["topic_id"] == t3 for r in d3["recommendations"])

    # Step 16-17: Complete a RevisionSession on Topic 3
    rev = RevisionSession(
        student_id=student_id,
        subject_id=subject_id,
        unit_id=unit_id,
        topic_id=t3,
        source_type="weak_area",
        source_weak_area=True,
        status="completed",
        started_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        completed_at=datetime.now(timezone.utc),
    )
    session.add(rev)
    session.commit()
    session.refresh(rev)
    ProgressService.on_revision_event(
        session=session,
        student_id=student_id,
        subject_id=subject_id,
        unit_id=unit_id,
        topic_id=t3,
        revision_id=rev.id,
        topic_title="Deadlock Prevention",
        completed=True,
    )

    # Step 18: Verify revision completion does NOT auto-clear weakness, but updates recommendation to retest
    d4 = client.get("/api/dashboard/overview", headers=headers).json()
    assert d4["total_weak_topics"] == 1
    assert d4["weak_topics"][0]["revised_since_weak_eval"] is True
    assert any(r["category"] == "retest_after_revision" and r["topic_id"] == t3 for r in d4["recommendations"])

    # Step 19: Verify consistency between /dashboard/overview and /dashboard/subjects/{id}/progress
    subj_prog = client.get(f"/api/dashboard/subjects/{subject_id}/progress", headers=headers).json()
    assert subj_prog["coverage_percentage"] == d4["subjects"][0]["coverage_percentage"]
    assert subj_prog["assessment_proficiency_percentage"] == d4["subjects"][0]["assessment_proficiency_percentage"]

    # Step 20: Measure dashboard overview latency (must be fast, < 500ms locally)
    t_start = time.perf_counter()
    perf_res = client.get("/api/dashboard/overview", headers=headers)
    elapsed_ms = (time.perf_counter() - t_start) * 1000.0
    assert perf_res.status_code == 200
    assert elapsed_ms < 500.0, f"Dashboard overview took {elapsed_ms:.1f}ms"
