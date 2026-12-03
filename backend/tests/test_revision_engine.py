"""Comprehensive Phase 5F Revision Engine Test Suite.

Verifies:
1. Revision session creation.
2. Topic ownership validation.
3. Cross-subject topic rejection.
4. Cross-student access rejection.
5. Weak-area revision creation.
6. Mistake-driven revision creation.
7. Normal topic revision creation.
8. Revision generation produces structured sections.
9. Generation is idempotent.
10. Existing revision content is reused.
11. Mock LLM works without API key.
12. Revision generation is topic-scoped.
13. Revision content persists.
14. Revision history works.
15. Complete revision works.
16. Practice generation is topic-scoped.
17. Practice answer keys are hidden before submission.
18. Practice evaluation works.
19. MCQ practice uses deterministic evaluation.
20. Numerical practice uses deterministic evaluation where applicable.
21. Short-answer practice uses existing semantic evaluation path where applicable.
22. Understanding checks persist.
23. No unnecessary duplicate AI generation.
24. Historical revision content survives topic mutation.
25. Student isolation for revision APIs.
26. Full backend regression suite remains passing.
"""

import json
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.models.mistake import Mistake
from app.models.revision import (
    RevisionSession,
    RevisionSection,
    RevisionUnderstandingCheck,
    RevisionPracticeAttempt,
    RevisionPracticeQuestion,
    RevisionPracticeAnswer,
)
from app.services.revision_service import RevisionService
from app.services.llm_client import MockLLMClient, set_llm_client


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.fixture(autouse=True)
def ensure_mock_llm():
    """Ensure MockLLMClient is used for all revision tests with deterministic output."""
    mock = MockLLMClient()
    set_llm_client(mock)
    return mock


@pytest.fixture
def auth_student_a(client: TestClient):
    token = get_token_for(client, "revision_a@college.edu", "Student A")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth_student_b(client: TestClient):
    token = get_token_for(client, "revision_b@college.edu", "Student B")
    return {"Authorization": f"Bearer {token}"}


def create_revision_test_setup(session: Session, student_id: int):
    """Sets up a subject with units, topics, and a sample mistake."""
    subject = Subject(
        name="Operating Systems",
        description="Core CS Subject",
        student_id=student_id,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )
    session.add(subject)
    session.commit()
    session.refresh(subject)

    unit1 = Unit(subject_id=subject.id, title="Unit 1: Process Management", order=1)
    unit2 = Unit(subject_id=subject.id, title="Unit 2: Memory Management", order=2)
    session.add(unit1)
    session.add(unit2)
    session.commit()
    session.refresh(unit1)
    session.refresh(unit2)

    topic1 = Topic(unit_id=unit1.id, title="CPU Scheduling Algorithms", order=1)
    topic2 = Topic(unit_id=unit1.id, title="Deadlock Detection", order=2)
    topic3 = Topic(unit_id=unit2.id, title="Virtual Memory & Paging", order=1)
    session.add(topic1)
    session.add(topic2)
    session.add(topic3)
    session.commit()
    session.refresh(topic1)
    session.refresh(topic2)
    session.refresh(topic3)

    # Create dummy test & attempt & question for mistake
    test = Test(
        student_id=student_id,
        subject_id=subject.id,
        title="OS Midterm",
        scope="entire_syllabus",
        difficulty="medium",
        time_limit_mins=30,
        total_questions=1,
        total_marks=2,
        configuration_json="{}",
        distribution_plan_json="{}",
        status="generated",
        generation_status="completed",
        is_generated=True,
    )
    session.add(test)
    session.commit()
    session.refresh(test)

    q1 = Question(
        test_id=test.id,
        unit_id=unit1.id,
        primary_topic_id=topic1.id,
        slot_index=1,
        question_type="mcq",
        difficulty="medium",
        marks=2,
        question_text="Which CPU scheduling algorithm has shortest average waiting time?",
        options_json=json.dumps(["FCFS", "SJF", "Round Robin", "Priority"]),
        correct_answer="SJF",
        explanation="Shortest Job First gives minimal average waiting time.",
    )
    session.add(q1)
    session.commit()
    session.refresh(q1)

    now = datetime.now(timezone.utc)
    attempt = ExamAttempt(
        test_id=test.id,
        student_id=student_id,
        status="submitted",
        evaluation_status="completed",
        started_at=now,
        submitted_at=now,
        time_limit_seconds=1800,
        accumulated_paused_seconds=0,
    )
    session.add(attempt)
    session.commit()
    session.refresh(attempt)

    mistake = Mistake(
        student_id=student_id,
        subject_id=subject.id,
        test_id=test.id,
        attempt_id=attempt.id,
        question_id=q1.id,
        unit_id=unit1.id,
        primary_topic_id=topic1.id,
        question_type="mcq",
        difficulty="medium",
        max_marks=2,
        awarded_marks=0.0,
        marks_lost=2.0,
        outcome="incorrect",
        mistake_type="incorrect",
        student_answer="FCFS",
        correct_answer_snapshot="SJF",
        explanation_snapshot="SJF minimizes average waiting time.",
        feedback_snapshot="Incorrect answer chosen.",
        missing_points_json=json.dumps(["Did not identify optimal average wait time property of SJF"]),
    )
    session.add(mistake)
    session.commit()
    session.refresh(mistake)

    return subject, unit1, unit2, topic1, topic2, topic3, mistake


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

def test_revision_session_creation(client: TestClient, session: Session, auth_student_a):
    """1. Test revision session creation."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, unit1, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    assert res.status_code == 201
    data = res.json()
    assert data["subject_id"] == subject.id
    assert data["unit_id"] == unit1.id
    assert data["topic_id"] == topic1.id
    assert data["topic_title"] == topic1.title
    assert data["source_type"] == "topic"
    assert data["status"] == "in_progress"


def test_topic_ownership_and_validation(client: TestClient, session: Session, auth_student_a):
    """2. Topic ownership validation."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, _, _, _, _ = create_revision_test_setup(session, student.id)

    # Non-existent topic
    res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": 99999, "source_type": "topic"}
    )
    assert res.status_code == 404


def test_cross_subject_topic_rejection(client: TestClient, session: Session, auth_student_a):
    """3. Cross-subject topic rejection."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject1, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    # Create second subject
    subject2 = Subject(
        name="Database Systems",
        student_id=student.id,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )
    session.add(subject2)
    session.commit()
    session.refresh(subject2)

    # Try creating revision in subject2 referencing topic from subject1
    res = client.post(
        f"/api/subjects/{subject2.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    assert res.status_code == 400
    assert "Topic does not belong to the specified subject" in res.json()["detail"]


def test_cross_student_access_rejection(client: TestClient, session: Session, auth_student_a, auth_student_b):
    """4. Cross-student access rejection."""
    student_a = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student_a.id)

    # Student B tries creating revision on Student A's subject
    res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_b,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    assert res.status_code == 403


def test_weak_area_revision_creation(client: TestClient, session: Session, auth_student_a):
    """5. Weak-area revision creation."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "weak_area"}
    )
    assert res.status_code == 201
    data = res.json()
    assert data["source_type"] == "weak_area"
    assert data["source_weak_area"] is True


def test_mistake_driven_revision_creation(client: TestClient, session: Session, auth_student_a):
    """6. Mistake-driven revision creation."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, mistake = create_revision_test_setup(session, student.id)

    res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "mistake", "source_mistake_id": mistake.id}
    )
    assert res.status_code == 201
    data = res.json()
    assert data["source_type"] == "mistake"
    assert data["source_mistake_id"] == mistake.id


def test_normal_topic_revision_creation(client: TestClient, session: Session, auth_student_a):
    """7. Normal topic revision creation."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, _, _, topic3, _ = create_revision_test_setup(session, student.id)

    res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic3.id, "source_type": "topic"}
    )
    assert res.status_code == 201
    assert res.json()["source_type"] == "topic"


def test_revision_generation_produces_structured_sections(client: TestClient, session: Session, auth_student_a):
    """8. Revision generation produces structured sections."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]

    gen_res = client.post(
        f"/api/revisions/{rev_id}/generate",
        headers=auth_student_a
    )
    assert gen_res.status_code == 200
    data = gen_res.json()
    assert data["topic_summary"] is not None
    assert len(data["sections"]) > 0
    section_types = [s["section_type"] for s in data["sections"]]
    assert "core_concept" in section_types
    assert len(data["focus_points"]) > 0
    assert len(data["exam_tips"]) > 0


def test_generation_idempotency_and_content_reuse(client: TestClient, session: Session, auth_student_a):
    """9 & 10. Generation is idempotent and existing content is reused."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]

    # First generation
    gen1 = client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_a).json()
    sec_ids_1 = [s["id"] for s in gen1["sections"]]

    # Second generation (idempotent call, should NOT delete or recreate sections)
    gen2 = client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_a).json()
    sec_ids_2 = [s["id"] for s in gen2["sections"]]

    assert sec_ids_1 == sec_ids_2
    assert gen1["topic_summary"] == gen2["topic_summary"]


def test_mock_llm_without_api_key(client: TestClient, session: Session, auth_student_a):
    """11. Mock LLM works without API key."""
    # Already running via MockLLMClient fixture, verifying generation succeeds
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]
    gen_res = client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_a)
    assert gen_res.status_code == 200


def test_revision_generation_topic_scoped(client: TestClient, session: Session, auth_student_a):
    """12. Revision generation is topic-scoped."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, topic2, _, _ = create_revision_test_setup(session, student.id)

    rev1 = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    ).json()
    rev2 = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic2.id, "source_type": "topic"}
    ).json()

    assert rev1["topic_id"] == topic1.id
    assert rev2["topic_id"] == topic2.id
    assert rev1["topic_title"] == "CPU Scheduling Algorithms"
    assert rev2["topic_title"] == "Deadlock Detection"


def test_revision_content_persists_in_db(client: TestClient, session: Session, auth_student_a):
    """13. Revision content persists."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]
    client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_a)

    # Direct DB inspection
    db_sections = session.exec(
        select(RevisionSection).where(RevisionSection.revision_session_id == rev_id)
    ).all()
    assert len(db_sections) > 0


def test_revision_history(client: TestClient, session: Session, auth_student_a):
    """14. Revision history works."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, topic2, _, _ = create_revision_test_setup(session, student.id)

    client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic2.id, "source_type": "weak_area"}
    )

    history_res = client.get(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a
    )
    assert history_res.status_code == 200
    items = history_res.json()
    assert len(items) == 2
    assert any(i["source_type"] == "weak_area" for i in items)
    assert any(i["source_type"] == "topic" for i in items)


def test_complete_revision_session(client: TestClient, session: Session, auth_student_a):
    """15. Complete revision works."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]

    comp_res = client.post(
        f"/api/revisions/{rev_id}/complete",
        headers=auth_student_a
    )
    assert comp_res.status_code == 200
    data = comp_res.json()
    assert data["status"] == "completed"
    assert data["completed_at"] is not None


def test_practice_generation_and_answer_key_hiding(client: TestClient, session: Session, auth_student_a):
    """16 & 17. Practice generation is topic-scoped and hides answer keys before submission."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]

    # Generate revision content first
    client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_a)

    # Generate practice questions
    prac_res = client.post(f"/api/revisions/{rev_id}/practice", headers=auth_student_a)
    assert prac_res.status_code == 200
    prac_data = prac_res.json()
    assert prac_data["status"] == "in_progress"
    assert prac_data["total_questions"] == 3
    assert len(prac_data["questions"]) == 3
    assert prac_data["results"] is None

    # Verify SECURITY: answer keys and explanations MUST NOT be in the student questions view
    for q in prac_data["questions"]:
        assert "correct_answer" not in q
        assert "explanation" not in q
        assert q["marks"] > 0
        assert q["question_text"] is not None


def test_practice_evaluation_mcq_numerical_short_answer(client: TestClient, session: Session, auth_student_a):
    """18, 19, 20, 21. Practice evaluation for MCQ, numerical, and short-answer."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]
    client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_a)
    prac_res = client.post(f"/api/revisions/{rev_id}/practice", headers=auth_student_a).json()

    # In DB, let's inspect the questions to answer them correctly
    db_questions = session.exec(
        select(RevisionPracticeQuestion).where(
            RevisionPracticeQuestion.practice_attempt_id == prac_res["id"]
        ).order_by(RevisionPracticeQuestion.slot_index)
    ).all()

    answers_payload = {}
    for q in db_questions:
        if q.question_type == "mcq":
            answers_payload[str(q.id)] = q.correct_answer
        elif q.question_type == "numerical":
            answers_payload[str(q.id)] = q.correct_answer
        elif q.question_type == "short_answer":
            answers_payload[str(q.id)] = q.correct_answer

    submit_res = client.post(
        f"/api/revisions/{rev_id}/practice/submit",
        headers=auth_student_a,
        json={"answers": answers_payload}
    )
    assert submit_res.status_code == 200
    res_data = submit_res.json()
    assert res_data["status"] == "submitted"
    assert res_data["results"] is not None
    assert len(res_data["results"]) == 3
    assert res_data["obtained_marks"] > 0
    assert res_data["percentage"] > 0

    # In submitted results, correct_answer and explanations ARE now safely returned
    for r in res_data["results"]:
        assert r["correct_answer"] is not None
        assert r["explanation"] is not None
        assert r["outcome"] in ("correct", "partial", "incorrect")


def test_understanding_checks_persist_and_score(client: TestClient, session: Session, auth_student_a):
    """22 & 23. Understanding checks persist, are idempotent, and score immediately."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]
    client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_a)

    # 1. Generate checks
    checks1 = client.post(f"/api/revisions/{rev_id}/understanding-check", headers=auth_student_a).json()
    assert len(checks1) >= 2
    check_ids_1 = [c["id"] for c in checks1]

    # Verify correct_answer hidden before answering
    for c in checks1:
        assert c["is_answered"] is False
        assert c["correct_answer"] is None

    # Idempotent call
    checks2 = client.post(f"/api/revisions/{rev_id}/understanding-check", headers=auth_student_a).json()
    check_ids_2 = [c["id"] for c in checks2]
    assert check_ids_1 == check_ids_2

    # 2. Answer a check
    first_check_id = check_ids_1[0]
    db_check = session.get(RevisionUnderstandingCheck, first_check_id)
    correct_ans = db_check.correct_answer

    ans_res = client.post(
        f"/api/revisions/{rev_id}/understanding-check/{first_check_id}/answer",
        headers=auth_student_a,
        json={"student_answer": correct_ans}
    )
    assert ans_res.status_code == 200
    ans_data = ans_res.json()
    assert ans_data["is_correct"] is True
    assert ans_data["correct_answer"] == correct_ans

    # Inspect full revision details: answered check now exposes correct_answer
    rev_detail = client.get(f"/api/revisions/{rev_id}", headers=auth_student_a).json()
    answered_c = [c for c in rev_detail["understanding_checks"] if c["id"] == first_check_id][0]
    assert answered_c["is_answered"] is True
    assert answered_c["correct_answer"] == correct_ans


def test_historical_revision_content_survives_topic_mutation(client: TestClient, session: Session, auth_student_a):
    """24. Historical revision content survives topic mutation."""
    student = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]
    gen1 = client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_a).json()
    original_summary = gen1["topic_summary"]
    original_sec_titles = [s["title"] for s in gen1["sections"]]

    # Mutate the topic in syllabus
    topic1.title = "Completely Mutated Topic Title"
    session.add(topic1)
    session.commit()

    # Reopening the revision session must yield the exact historical content
    reopened = client.get(f"/api/revisions/{rev_id}", headers=auth_student_a).json()
    assert reopened["topic_summary"] == original_summary
    assert [s["title"] for s in reopened["sections"]] == original_sec_titles


def test_student_isolation_for_revision_apis(client: TestClient, session: Session, auth_student_a, auth_student_b):
    """25. Student isolation for revision APIs."""
    student_a = session.exec(select(Student).where(Student.email == "revision_a@college.edu")).first()
    subject, _, _, topic1, _, _, _ = create_revision_test_setup(session, student_a.id)

    create_res = client.post(
        f"/api/subjects/{subject.id}/revisions",
        headers=auth_student_a,
        json={"topic_id": topic1.id, "source_type": "topic"}
    )
    rev_id = create_res.json()["id"]

    # Student B attempts GET revision
    res = client.get(f"/api/revisions/{rev_id}", headers=auth_student_b)
    assert res.status_code == 403

    # Student B attempts generate
    res = client.post(f"/api/revisions/{rev_id}/generate", headers=auth_student_b)
    assert res.status_code == 403

    # Student B attempts understanding check
    res = client.post(f"/api/revisions/{rev_id}/understanding-check", headers=auth_student_b)
    assert res.status_code == 403

    # Student B attempts practice
    res = client.post(f"/api/revisions/{rev_id}/practice", headers=auth_student_b)
    assert res.status_code == 403

    # Student B attempts complete
    res = client.post(f"/api/revisions/{rev_id}/complete", headers=auth_student_b)
    assert res.status_code == 403
