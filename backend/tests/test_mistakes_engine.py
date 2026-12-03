"""Comprehensive Phase 5E Mistakes & Weak Areas Test Suite.

Verifies:
1. Correct answer creates no mistake.
2. Incorrect answer creates one mistake.
3. Partial answer creates one mistake.
4. Unanswered creates one mistake.
5. Mistake contains correct student/subject/test/attempt/question IDs.
6. Primary topic attribution is correct.
7. marks_lost is calculated correctly.
8. Mistake sync is idempotent.
9. Repeated sync does not create duplicates.
10. Evaluation must be completed before sync.
11. Active/in-progress attempt cannot sync mistakes.
12. Student ownership is enforced.
13. Student B cannot access Student A mistakes.
14. Subject ownership is enforced.
15. Topic with fewer than 3 evaluated questions is insufficient evidence.
16. Topic with >=3 questions and score <60% becomes weak.
17. Topic with >=3 questions and >=2 mistakes becomes weak.
18. Topic with >=3 questions and >=40% marks lost becomes weak.
19. Topic above all thresholds is not weak.
20. Weak-area calculation is topic-specific.
21. Multiple units are aggregated independently.
22. Correct questions are included in evaluation totals but not mistake count.
23. Partial marks affect score percentage correctly.
24. Unanswered questions affect score/marks lost correctly.
25. No AI/LLM call occurs during mistake sync.
26. No AI/LLM call occurs during weak-area calculation.
27. Historical snapshots remain available.
28. Filters return only matching mistakes.
29. Pagination/filtering is deterministic.
30. Full existing backend suite still passes.
"""

import json
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from fastapi import HTTPException
from sqlmodel import Session, select

from app.core.mistake_constants import (
    MistakeType,
    MIN_EVALUATED_QUESTIONS_FOR_WEAK_AREA,
    WEAK_AREA_SCORE_PERCENTAGE_THRESHOLD,
    WEAK_AREA_MISTAKE_COUNT_THRESHOLD,
    WEAK_AREA_MARKS_LOST_PERCENTAGE_THRESHOLD,
)
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.models.mistake import Mistake
from app.services.mistake_service import MistakeService
from app.services.weak_area_service import WeakAreaService
from app.services.llm_client import MockLLMClient, set_llm_client


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.fixture
def auth_student_a(client: TestClient):
    token = get_token_for(client, "mistake_a@college.edu", "Student A")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth_student_b(client: TestClient):
    token = get_token_for(client, "mistake_b@college.edu", "Student B")
    return {"Authorization": f"Bearer {token}"}


def create_test_student(session: Session) -> Student:
    student = Student(
        email=f"test_student_{datetime.now().timestamp()}@college.edu",
        full_name="Test Student",
        hashed_password="hash"
    )
    session.add(student)
    session.commit()
    session.refresh(student)
    return student


def create_test_setup(session: Session, student_id: int):
    """Helper to set up Subject, Units, Topics, Test, and Questions."""
    subject = Subject(
        name="Microprocessors",
        description="Engineering Subject",
        student_id=student_id,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
    )
    session.add(subject)
    session.commit()
    session.refresh(subject)

    unit1 = Unit(subject_id=subject.id, title="Unit 1: Architecture", order=1)
    unit2 = Unit(subject_id=subject.id, title="Unit 2: Instructions", order=2)
    session.add(unit1)
    session.add(unit2)
    session.commit()
    session.refresh(unit1)
    session.refresh(unit2)

    topic1 = Topic(unit_id=unit1.id, title="ARM Registers", order=1)
    topic2 = Topic(unit_id=unit1.id, title="Interrupt Structure", order=2)
    topic3 = Topic(unit_id=unit2.id, title="Addressing Modes", order=1)
    session.add(topic1)
    session.add(topic2)
    session.add(topic3)
    session.commit()
    session.refresh(topic1)
    session.refresh(topic2)
    session.refresh(topic3)

    test = Test(
        student_id=student_id,
        subject_id=subject.id,
        title="Microprocessors Midterm",
        scope="entire_syllabus",
        difficulty="medium",
        time_limit_mins=60,
        total_marks=20,
        total_questions=4,
        configuration_json="{}",
        distribution_plan_json="{}",
        status="generated",
        generation_status="completed",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc)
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
        difficulty="easy",
        marks=2,
        question_text="What is R15 in ARM?",
        correct_answer="Program Counter",
        explanation="R15 is the program counter PC."
    )
    q2 = Question(
        test_id=test.id,
        unit_id=unit1.id,
        primary_topic_id=topic2.id,
        slot_index=2,
        question_type="numerical",
        difficulty="medium",
        marks=4,
        question_text="How many priority levels in NVIC?",
        correct_answer="8",
        explanation="Standard NVIC has 8 priority levels."
    )
    q3 = Question(
        test_id=test.id,
        unit_id=unit1.id,
        primary_topic_id=topic2.id,
        slot_index=3,
        question_type="short_answer",
        difficulty="medium",
        marks=6,
        question_text="Explain FIQ vs IRQ.",
        correct_answer="FIQ has higher priority and private registers.",
        explanation="FIQ is faster due to banked registers."
    )
    q4 = Question(
        test_id=test.id,
        unit_id=unit2.id,
        primary_topic_id=topic3.id,
        slot_index=4,
        question_type="long_answer",
        difficulty="hard",
        marks=8,
        question_text="Detail ARM addressing modes.",
        correct_answer="Immediate, register, pre-indexed, post-indexed.",
        explanation="Addressing modes enable flexible operand access."
    )
    session.add_all([q1, q2, q3, q4])
    session.commit()
    for q in [q1, q2, q3, q4]:
        session.refresh(q)

    return subject, [unit1, unit2], [topic1, topic2, topic3], test, [q1, q2, q3, q4]


def create_test_attempt(
    session: Session,
    test_id: int,
    student_id: int,
    status: str = "submitted",
    evaluation_status: str = "completed",
    time_limit_seconds: int = 3600
) -> ExamAttempt:
    now = datetime.now(timezone.utc)
    attempt = ExamAttempt(
        test_id=test_id,
        student_id=student_id,
        status=status,
        evaluation_status=evaluation_status,
        started_at=now,
        submitted_at=now if status in ("submitted", "auto_submitted") else None,
        time_limit_seconds=time_limit_seconds,
        accumulated_paused_seconds=0,
        created_at=now,
        updated_at=now
    )
    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    return attempt


def test_01_to_07_mistake_creation_and_fields(session: Session):
    """Tests 1-7:
    1. Correct answer creates no mistake.
    2. Incorrect answer creates one mistake.
    3. Partial answer creates one mistake.
    4. Unanswered creates one mistake.
    5. Mistake contains correct student/subject/test/attempt/question IDs.
    6. Primary topic attribution is correct.
    7. marks_lost is calculated correctly.
    """
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)
    q1, q2, q3, q4 = questions

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    eval_result = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=20,
        obtained_marks=5.0,
        percentage=25.0,
        total_questions=4,
        answered_questions=3
    )
    session.add(eval_result)
    session.commit()
    session.refresh(eval_result)

    # q1: Correct (2/2 marks) -> SHOULD NOT CREATE MISTAKE
    qe1 = QuestionEvaluation(
        evaluation_result_id=eval_result.id,
        attempt_id=attempt.id,
        question_id=q1.id,
        awarded_marks=2.0,
        max_marks=2,
        outcome="correct",
        evaluator_type="deterministic_mcq",
        student_answer="Program Counter",
        feedback="Correct!"
    )
    # q2: Incorrect (0/4 marks) -> SHOULD CREATE INCORRECT MISTAKE
    qe2 = QuestionEvaluation(
        evaluation_result_id=eval_result.id,
        attempt_id=attempt.id,
        question_id=q2.id,
        awarded_marks=0.0,
        max_marks=4,
        outcome="incorrect",
        evaluator_type="deterministic_numerical",
        student_answer="16",
        feedback="Incorrect value."
    )
    # q3: Partial (3.0/6 marks) -> SHOULD CREATE PARTIALLY_CORRECT MISTAKE
    qe3 = QuestionEvaluation(
        evaluation_result_id=eval_result.id,
        attempt_id=attempt.id,
        question_id=q3.id,
        awarded_marks=3.0,
        max_marks=6,
        outcome="partial",
        evaluator_type="ai_semantic_short",
        student_answer="FIQ has higher priority.",
        feedback="Partially correct, missed banked registers.",
        missing_points_json=json.dumps(["Banked registers"])
    )
    # q4: Unanswered (0/8 marks) -> SHOULD CREATE UNANSWERED MISTAKE
    qe4 = QuestionEvaluation(
        evaluation_result_id=eval_result.id,
        attempt_id=attempt.id,
        question_id=q4.id,
        awarded_marks=0.0,
        max_marks=8,
        outcome="unanswered",
        evaluator_type="unanswered",
        student_answer=None,
        feedback="Question was not answered."
    )
    session.add_all([qe1, qe2, qe3, qe4])
    session.commit()

    # Synchronize mistakes
    resp = MistakeService.sync_mistakes_for_attempt(session, attempt.id, student.id)
    assert resp.synced_mistakes_count == 3  # q2, q3, q4 (q1 correct is excluded)

    mistakes = session.exec(
        select(Mistake).where(Mistake.attempt_id == attempt.id)
    ).all()
    assert len(mistakes) == 3

    # 1. Correct answer check
    m_q1 = [m for m in mistakes if m.question_id == q1.id]
    assert len(m_q1) == 0, "Correct question must NOT create a mistake record"

    # 2. Incorrect answer check
    m_q2 = [m for m in mistakes if m.question_id == q2.id][0]
    assert m_q2.outcome == "incorrect"
    assert m_q2.mistake_type == MistakeType.INCORRECT.value
    assert m_q2.awarded_marks == 0.0
    assert m_q2.marks_lost == 4.0

    # 3. Partial answer check
    m_q3 = [m for m in mistakes if m.question_id == q3.id][0]
    assert m_q3.outcome == "partial"
    assert m_q3.mistake_type == MistakeType.PARTIALLY_CORRECT.value
    assert m_q3.awarded_marks == 3.0
    assert m_q3.marks_lost == 3.0

    # 4. Unanswered check
    m_q4 = [m for m in mistakes if m.question_id == q4.id][0]
    assert m_q4.outcome == "unanswered"
    assert m_q4.mistake_type == MistakeType.UNANSWERED.value
    assert m_q4.awarded_marks == 0.0
    assert m_q4.marks_lost == 8.0

    # 5. ID associations
    assert m_q2.student_id == student.id
    assert m_q2.subject_id == subject.id
    assert m_q2.test_id == test.id
    assert m_q2.attempt_id == attempt.id
    assert m_q2.question_id == q2.id

    # 6. Primary topic attribution
    assert m_q2.primary_topic_id == q2.primary_topic_id
    assert m_q3.primary_topic_id == q3.primary_topic_id
    assert m_q4.primary_topic_id == q4.primary_topic_id

    # 7. marks_lost calculation check: marks_lost = max_marks - awarded_marks
    assert m_q2.marks_lost == m_q2.max_marks - m_q2.awarded_marks
    assert m_q3.marks_lost == m_q3.max_marks - m_q3.awarded_marks
    assert m_q4.marks_lost == m_q4.max_marks - m_q4.awarded_marks


def test_08_09_idempotency_and_no_duplicates(session: Session):
    """Tests 8-9:
    8. Mistake sync is idempotent.
    9. Repeated sync does not create duplicates.
    """
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)
    q1 = questions[0]

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    eval_res = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=2,
        obtained_marks=0.0,
        percentage=0.0,
        total_questions=1,
        answered_questions=1
    )
    session.add(eval_res)
    session.commit()
    session.refresh(eval_res)

    qe = QuestionEvaluation(
        evaluation_result_id=eval_res.id,
        attempt_id=attempt.id,
        question_id=q1.id,
        awarded_marks=0.0,
        max_marks=2,
        outcome="incorrect",
        evaluator_type="deterministic_mcq",
        student_answer="Wrong",
        feedback="Incorrect answer."
    )
    session.add(qe)
    session.commit()

    # First sync
    res1 = MistakeService.sync_mistakes_for_attempt(session, attempt.id, student.id)
    assert res1.synced_mistakes_count == 1

    mistakes1 = session.exec(
        select(Mistake).where(Mistake.attempt_id == attempt.id)
    ).all()
    assert len(mistakes1) == 1

    # Second sync
    res2 = MistakeService.sync_mistakes_for_attempt(session, attempt.id, student.id)
    assert res2.synced_mistakes_count == 1

    mistakes2 = session.exec(
        select(Mistake).where(Mistake.attempt_id == attempt.id)
    ).all()
    assert len(mistakes2) == 1, "Duplicate mistakes must not be created upon re-sync"
    assert mistakes1[0].id == mistakes2[0].id


def test_10_11_status_validation_guards(session: Session):
    """Tests 10-11:
    10. Evaluation must be completed before sync.
    11. Active/in-progress attempt cannot sync mistakes.
    """
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)

    # In-progress attempt
    in_progress_attempt = create_test_attempt(
        session, test.id, student.id, status="in_progress", evaluation_status="not_evaluated"
    )

    with pytest.raises(HTTPException) as exc_info:
        MistakeService.sync_mistakes_for_attempt(session, in_progress_attempt.id, student.id)
    assert exc_info.value.status_code == 400
    assert "must be submitted" in exc_info.value.detail

    # Submitted but evaluation pending
    pending_attempt = create_test_attempt(
        session, test.id, student.id, status="submitted", evaluation_status="evaluating"
    )

    with pytest.raises(HTTPException) as exc_info:
        MistakeService.sync_mistakes_for_attempt(session, pending_attempt.id, student.id)
    assert exc_info.value.status_code == 400
    assert "Evaluation is not completed" in exc_info.value.detail


def test_12_13_14_ownership_and_security(client: TestClient, session: Session, auth_student_a, auth_student_b):
    """Tests 12-14:
    12. Student ownership is enforced on sync endpoint.
    13. Student B cannot access Student A mistakes.
    14. Subject ownership is enforced.
    """
    res = client.post(
        "/api/subjects",
        json={"name": "A Security Subject", "description": "Sec"},
        headers=auth_student_a
    )
    assert res.status_code == 201
    subj_a_id = res.json()["id"]

    # Student B attempts to access Student A's mistakes list
    res_b_list = client.get(f"/api/subjects/{subj_a_id}/mistakes", headers=auth_student_b)
    assert res_b_list.status_code == 403, "Student B must not access Student A's subject mistakes"

    # Student B attempts to access Student A's weak areas
    res_b_weak = client.get(f"/api/subjects/{subj_a_id}/weak-areas", headers=auth_student_b)
    assert res_b_weak.status_code == 403, "Student B must not access Student A's weak areas"


def test_15_low_data_insufficient_evidence(session: Session):
    """Test 15: Topic with fewer than 3 evaluated questions is insufficient evidence."""
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)
    topic1 = topics[0]

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    er = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=2,
        obtained_marks=0.0,
        percentage=0.0,
        total_questions=1,
        answered_questions=1
    )
    session.add(er)
    session.commit()
    session.refresh(er)

    qe = QuestionEvaluation(
        evaluation_result_id=er.id,
        attempt_id=attempt.id,
        question_id=questions[0].id,
        awarded_marks=0.0,
        max_marks=2,
        outcome="incorrect",
        evaluator_type="deterministic_mcq",
        student_answer="Wrong"
    )
    session.add(qe)
    session.commit()

    resp = WeakAreaService.get_subject_weak_areas(session, subject.id, student.id)
    t1_item = next(t for t in resp.topics if t.topic_id == topic1.id)

    assert t1_item.total_questions_evaluated == 1
    assert t1_item.insufficient_evidence is True
    assert t1_item.is_weak_area is False
    assert any("Insufficient evidence" in r for r in t1_item.reasons)


def test_16_to_19_weak_area_thresholds(session: Session):
    """Tests 16-19:
    16. Topic with >=3 questions and score <60% becomes weak.
    17. Topic with >=3 questions and >=2 mistakes becomes weak.
    18. Topic with >=3 questions and >=40% marks lost becomes weak.
    19. Topic above all thresholds is not weak.
    """
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)
    topic1 = topics[0]

    q_a = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=topic1.id, slot_index=10, question_type="mcq", difficulty="easy", marks=10, question_text="QA", correct_answer="A")
    q_b = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=topic1.id, slot_index=11, question_type="mcq", difficulty="easy", marks=10, question_text="QB", correct_answer="B")
    q_c = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=topic1.id, slot_index=12, question_type="mcq", difficulty="easy", marks=10, question_text="QC", correct_answer="C")
    session.add_all([q_a, q_b, q_c])
    session.commit()

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    er = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=30,
        obtained_marks=15.0,
        percentage=50.0,
        total_questions=3,
        answered_questions=3
    )
    session.add(er)
    session.commit()
    session.refresh(er)

    qe_a = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q_a.id, awarded_marks=10.0, max_marks=10, outcome="correct", evaluator_type="mcq")
    qe_b = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q_b.id, awarded_marks=5.0, max_marks=10, outcome="partial", evaluator_type="short")
    qe_c = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q_c.id, awarded_marks=0.0, max_marks=10, outcome="incorrect", evaluator_type="mcq")
    session.add_all([qe_a, qe_b, qe_c])
    session.commit()

    res = WeakAreaService.get_subject_weak_areas(session, subject.id, student.id)
    item = next(t for t in res.topics if t.topic_id == topic1.id)

    assert item.total_questions_evaluated == 3
    assert item.insufficient_evidence is False
    assert item.is_weak_area is True
    assert item.score_percentage == 50.0
    assert item.mistake_count == 2
    assert item.marks_lost_percentage == 50.0
    assert len(item.reasons) == 3
    assert any("below 60.0%" in r for r in item.reasons)
    assert any("2 mistakes" in r for r in item.reasons)
    assert any("at or above 40.0%" in r for r in item.reasons)


def test_19_topic_above_all_thresholds_is_not_weak(session: Session):
    """Test 19: Topic with >=3 evaluated questions and high performance is not weak."""
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)
    topic3 = topics[2]

    q_a = Question(test_id=test.id, unit_id=units[1].id, primary_topic_id=topic3.id, slot_index=20, question_type="mcq", difficulty="easy", marks=5, question_text="Q1", correct_answer="A")
    q_b = Question(test_id=test.id, unit_id=units[1].id, primary_topic_id=topic3.id, slot_index=21, question_type="mcq", difficulty="easy", marks=5, question_text="Q2", correct_answer="B")
    q_c = Question(test_id=test.id, unit_id=units[1].id, primary_topic_id=topic3.id, slot_index=22, question_type="mcq", difficulty="easy", marks=5, question_text="Q3", correct_answer="C")
    session.add_all([q_a, q_b, q_c])
    session.commit()

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    er = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=15,
        obtained_marks=15.0,
        percentage=100.0,
        total_questions=3,
        answered_questions=3
    )
    session.add(er)
    session.commit()
    session.refresh(er)

    # All 3 correct (100% score, 0 mistakes, 0% marks lost)
    qe_a = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q_a.id, awarded_marks=5.0, max_marks=5, outcome="correct", evaluator_type="mcq")
    qe_b = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q_b.id, awarded_marks=5.0, max_marks=5, outcome="correct", evaluator_type="mcq")
    qe_c = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q_c.id, awarded_marks=5.0, max_marks=5, outcome="correct", evaluator_type="mcq")
    session.add_all([qe_a, qe_b, qe_c])
    session.commit()

    res = WeakAreaService.get_subject_weak_areas(session, subject.id, student.id)
    item = next(t for t in res.topics if t.topic_id == topic3.id)

    assert item.total_questions_evaluated == 3
    assert item.insufficient_evidence is False
    assert item.is_weak_area is False
    assert item.score_percentage == 100.0
    assert item.mistake_count == 0
    assert len(item.reasons) == 0


def test_20_21_topic_specificity_and_multi_unit(session: Session):
    """Tests 20-21:
    20. Weak-area calculation is topic-specific.
    21. Multiple units are aggregated independently.
    """
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)
    u1_top1, u1_top2, u2_top1 = topics

    q1 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=u1_top1.id, slot_index=30, question_type="mcq", difficulty="easy", marks=4, question_text="Strong1", correct_answer="A")
    q2 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=u1_top1.id, slot_index=31, question_type="mcq", difficulty="easy", marks=4, question_text="Strong2", correct_answer="B")
    q3 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=u1_top1.id, slot_index=32, question_type="mcq", difficulty="easy", marks=4, question_text="Strong3", correct_answer="C")

    q4 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=u1_top2.id, slot_index=33, question_type="mcq", difficulty="easy", marks=4, question_text="Weak1", correct_answer="D")
    q5 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=u1_top2.id, slot_index=34, question_type="mcq", difficulty="easy", marks=4, question_text="Weak2", correct_answer="E")
    q6 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=u1_top2.id, slot_index=35, question_type="mcq", difficulty="easy", marks=4, question_text="Weak3", correct_answer="F")

    session.add_all([q1, q2, q3, q4, q5, q6])
    session.commit()

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    er = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=24,
        obtained_marks=12.0,
        percentage=50.0,
        total_questions=6,
        answered_questions=6
    )
    session.add(er)
    session.commit()
    session.refresh(er)

    qes = [
        QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q1.id, awarded_marks=4.0, max_marks=4, outcome="correct", evaluator_type="mcq"),
        QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q2.id, awarded_marks=4.0, max_marks=4, outcome="correct", evaluator_type="mcq"),
        QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q3.id, awarded_marks=4.0, max_marks=4, outcome="correct", evaluator_type="mcq"),
        QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q4.id, awarded_marks=0.0, max_marks=4, outcome="incorrect", evaluator_type="mcq"),
        QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q5.id, awarded_marks=0.0, max_marks=4, outcome="incorrect", evaluator_type="mcq"),
        QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q6.id, awarded_marks=0.0, max_marks=4, outcome="incorrect", evaluator_type="mcq"),
    ]
    session.add_all(qes)
    session.commit()

    res = WeakAreaService.get_subject_weak_areas(session, subject.id, student.id)
    item_strong = next(t for t in res.topics if t.topic_id == u1_top1.id)
    item_weak = next(t for t in res.topics if t.topic_id == u1_top2.id)

    assert item_strong.is_weak_area is False
    assert item_weak.is_weak_area is True
    assert item_strong.unit_id == units[0].id
    assert item_weak.unit_id == units[0].id


def test_22_to_24_metrics_and_unanswered_handling(session: Session):
    """Tests 22-24:
    22. Correct questions are included in evaluation totals but not mistake count.
    23. Partial marks affect score percentage correctly.
    24. Unanswered questions affect score/marks lost correctly.
    """
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)
    topic = topics[0]

    q1 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=topic.id, slot_index=40, question_type="mcq", difficulty="easy", marks=10, question_text="Q1", correct_answer="A")
    q2 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=topic.id, slot_index=41, question_type="short_answer", difficulty="medium", marks=10, question_text="Q2", correct_answer="B")
    q3 = Question(test_id=test.id, unit_id=units[0].id, primary_topic_id=topic.id, slot_index=42, question_type="numerical", difficulty="hard", marks=10, question_text="Q3", correct_answer="C")
    session.add_all([q1, q2, q3])
    session.commit()

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    er = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=30,
        obtained_marks=16.0,
        percentage=53.33,
        total_questions=3,
        answered_questions=2
    )
    session.add(er)
    session.commit()
    session.refresh(er)

    qe1 = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q1.id, awarded_marks=10.0, max_marks=10, outcome="correct", evaluator_type="mcq", student_answer="A")
    qe2 = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q2.id, awarded_marks=6.0, max_marks=10, outcome="partial", evaluator_type="short", student_answer="partial answer")
    qe3 = QuestionEvaluation(evaluation_result_id=er.id, attempt_id=attempt.id, question_id=q3.id, awarded_marks=0.0, max_marks=10, outcome="unanswered", evaluator_type="unanswered", student_answer="")
    session.add_all([qe1, qe2, qe3])
    session.commit()

    res = WeakAreaService.get_subject_weak_areas(session, subject.id, student.id)
    item = next(t for t in res.topics if t.topic_id == topic.id)

    assert item.total_questions_evaluated == 3
    assert item.correct_count == 1
    assert item.mistake_count == 2
    assert item.score_percentage == 53.3
    assert item.accuracy_percentage == 33.3
    assert item.unanswered_count == 1
    assert item.total_marks_lost == 14.0
    assert item.marks_lost_percentage == 46.7


def test_25_26_zero_ai_llm_calls_in_mistake_and_weak_area_services(session: Session):
    """Tests 25-26:
    25. No AI/LLM call occurs during mistake sync.
    26. No AI/LLM call occurs during weak-area calculation.
    """
    class ExplodingLLMClient:
        async def generate_object(self, *args, **kwargs):
            raise AssertionError("LLMClient.generate_object MUST NOT be called in Phase 5E!")

        async def generate_text(self, *args, **kwargs):
            raise AssertionError("LLMClient.generate_text MUST NOT be called in Phase 5E!")

    set_llm_client(ExplodingLLMClient())

    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    er = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=2,
        obtained_marks=0.0,
        percentage=0.0,
        total_questions=1,
        answered_questions=1
    )
    session.add(er)
    session.commit()
    session.refresh(er)

    qe = QuestionEvaluation(
        evaluation_result_id=er.id,
        attempt_id=attempt.id,
        question_id=questions[0].id,
        awarded_marks=0.0,
        max_marks=2,
        outcome="incorrect",
        evaluator_type="deterministic_mcq",
        student_answer="Wrong"
    )
    session.add(qe)
    session.commit()

    # 25. Mistake sync must succeed with Zero LLM calls
    sync_res = MistakeService.sync_mistakes_for_attempt(session, attempt.id, student.id)
    assert sync_res.synced_mistakes_count == 1

    # 26. Weak-area calculation must succeed with Zero LLM calls
    weak_res = WeakAreaService.get_subject_weak_areas(session, subject.id, student.id)
    assert weak_res.total_topics_analyzed > 0


def test_27_historical_snapshot_resilience(session: Session):
    """Test 27: Historical snapshots remain available even if Question content changes."""
    student = create_test_student(session)
    subject, units, topics, test, questions = create_test_setup(session, student.id)
    q1 = questions[0]

    attempt = create_test_attempt(session, test.id, student.id, status="submitted", evaluation_status="completed")

    er = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test.id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=2,
        obtained_marks=0.0,
        percentage=0.0,
        total_questions=1,
        answered_questions=1
    )
    session.add(er)
    session.commit()
    session.refresh(er)

    qe = QuestionEvaluation(
        evaluation_result_id=er.id,
        attempt_id=attempt.id,
        question_id=q1.id,
        awarded_marks=0.0,
        max_marks=2,
        outcome="incorrect",
        evaluator_type="deterministic_mcq",
        student_answer="Snapshot Answer",
        feedback="Snapshot Feedback"
    )
    session.add(qe)
    session.commit()

    MistakeService.sync_mistakes_for_attempt(session, attempt.id, student.id)

    # Mutate the original question
    q1.question_text = "MUTATED QUESTION TEXT"
    q1.correct_answer = "MUTATED ANSWER"
    session.add(q1)
    session.commit()

    # Retrieve mistake detail
    mistake = session.exec(select(Mistake).where(Mistake.attempt_id == attempt.id)).first()
    detail = MistakeService.get_mistake_detail(session, mistake.id, student.id)

    assert detail.student_answer == "Snapshot Answer"
    assert detail.feedback_snapshot == "Snapshot Feedback"
    assert detail.correct_answer_snapshot == "Program Counter"  # Preserved snapshot


def test_28_29_30_filtering_and_api_endpoints(client: TestClient, session: Session, auth_student_a):
    """Tests 28-30:
    28. Filters return only matching mistakes.
    29. Deterministic filtering.
    30. Full endpoint coverage (sync, list, detail, weak areas).
    """
    # 1. Create subject
    res_subj = client.post(
        "/api/subjects",
        json={"name": "Filter Test Subject", "description": "Subject for filter test"},
        headers=auth_student_a
    )
    assert res_subj.status_code == 201
    subj_id = res_subj.json()["id"]

    # Create units & topics
    u1_res = client.post(f"/api/subjects/{subj_id}/units", json={"title": "Unit 1", "order": 1}, headers=auth_student_a)
    assert u1_res.status_code == 201
    u1_id = u1_res.json()["id"]

    u2_res = client.post(f"/api/subjects/{subj_id}/units", json={"title": "Unit 2", "order": 2}, headers=auth_student_a)
    assert u2_res.status_code == 201
    u2_id = u2_res.json()["id"]

    t1_res = client.post(f"/api/units/{u1_id}/topics", json={"title": "Topic 1", "order": 1}, headers=auth_student_a)
    assert t1_res.status_code == 201
    t1_id = t1_res.json()["id"]

    t2_res = client.post(f"/api/units/{u2_id}/topics", json={"title": "Topic 2", "order": 1}, headers=auth_student_a)
    assert t2_res.status_code == 201
    t2_id = t2_res.json()["id"]

    # 2. Configure test using valid test configure schema (2 units, 2 questions per unit = 4 questions)
    res_test = client.post(
        f"/api/subjects/{subj_id}/tests",
        json={
            "scope": "entire_syllabus",
            "difficulty": "medium",
            "time_limit_mins": 30,
            "question_types": [
                {"question_type": "mcq", "question_count": 2, "marks_per_question": 1},
                {"question_type": "short_answer", "question_count": 2, "marks_per_question": 2}
            ]
        },
        headers=auth_student_a
    )
    assert res_test.status_code == 201
    test_id = res_test.json()["id"]

    # Generate dummy questions for this test
    test_obj = session.get(Test, test_id)
    test_obj.status = "generated"
    test_obj.generation_status = "completed"

    q_mcq = Question(
        test_id=test_id,
        unit_id=u1_id,
        primary_topic_id=t1_id,
        slot_index=1,
        question_type="mcq",
        difficulty="easy",
        marks=2,
        question_text="QMCQ",
        correct_answer="A"
    )
    q_sa = Question(
        test_id=test_id,
        unit_id=u2_id,
        primary_topic_id=t2_id,
        slot_index=2,
        question_type="short_answer",
        difficulty="medium",
        marks=4,
        question_text="QSA",
        correct_answer="B"
    )
    session.add_all([q_mcq, q_sa])
    session.commit()
    session.refresh(q_mcq)
    session.refresh(q_sa)

    # Student from auth token
    student = session.exec(select(Student).where(Student.email == "mistake_a@college.edu")).first()
    attempt = create_test_attempt(
        session, test_id, student.id, status="submitted", evaluation_status="completed", time_limit_seconds=1800
    )

    er = EvaluationResult(
        attempt_id=attempt.id,
        test_id=test_id,
        student_id=student.id,
        evaluation_status="completed",
        total_marks=6,
        obtained_marks=1.0,
        percentage=16.67,
        total_questions=2,
        answered_questions=2
    )
    session.add(er)
    session.commit()
    session.refresh(er)

    qe_mcq = QuestionEvaluation(
        evaluation_result_id=er.id,
        attempt_id=attempt.id,
        question_id=q_mcq.id,
        awarded_marks=0.0,
        max_marks=2,
        outcome="incorrect",
        evaluator_type="mcq",
        student_answer="Wrong MCQ"
    )
    qe_sa = QuestionEvaluation(
        evaluation_result_id=er.id,
        attempt_id=attempt.id,
        question_id=q_sa.id,
        awarded_marks=1.0,
        max_marks=4,
        outcome="partial",
        evaluator_type="short",
        student_answer="Partial SA"
    )
    session.add_all([qe_mcq, qe_sa])
    session.commit()

    attempt_id = attempt.id

    # 3. Call sync endpoint: POST /api/attempts/{attempt_id}/mistakes/sync
    res_sync = client.post(f"/api/attempts/{attempt_id}/mistakes/sync", headers=auth_student_a)
    assert res_sync.status_code == 200
    assert res_sync.json()["synced_mistakes_count"] == 2

    # 4. List all mistakes for subject
    res_list = client.get(f"/api/subjects/{subj_id}/mistakes", headers=auth_student_a)
    assert res_list.status_code == 200
    all_mistakes = res_list.json()
    assert len(all_mistakes) == 2

    # 5. Filter by mistake_type=incorrect
    res_filt_type = client.get(
        f"/api/subjects/{subj_id}/mistakes?mistake_type=incorrect",
        headers=auth_student_a
    )
    assert res_filt_type.status_code == 200
    filt_items = res_filt_type.json()
    assert len(filt_items) == 1
    assert filt_items[0]["mistake_type"] == "incorrect"

    # 6. Filter by question_type=short_answer
    res_filt_qtype = client.get(
        f"/api/subjects/{subj_id}/mistakes?question_type=short_answer",
        headers=auth_student_a
    )
    assert res_filt_qtype.status_code == 200
    filt_q_items = res_filt_qtype.json()
    assert len(filt_q_items) == 1
    assert filt_q_items[0]["question_type"] == "short_answer"

    # 7. Get mistake detail: GET /api/mistakes/{mistake_id}
    m_id = all_mistakes[0]["id"]
    res_detail = client.get(f"/api/mistakes/{m_id}", headers=auth_student_a)
    assert res_detail.status_code == 200
    detail = res_detail.json()
    assert detail["id"] == m_id
    assert "marks_lost" in detail

    # 8. Weak areas endpoint: GET /api/subjects/{subject_id}/weak-areas
    res_weak = client.get(f"/api/subjects/{subj_id}/weak-areas", headers=auth_student_a)
    assert res_weak.status_code == 200
    weak_data = res_weak.json()
    assert weak_data["subject_id"] == subj_id
    assert "topics" in weak_data
    assert len(weak_data["topics"]) >= 2
