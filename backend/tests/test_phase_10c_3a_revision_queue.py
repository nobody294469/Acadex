"""Phase 10C.3A Regression Tests: Dashboard Revision Queue & Mistake-Driven Weak Topics."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlmodel import Session

from app.models.attempt import ExamAttempt
from app.models.mistake import Mistake
from app.models.question import Question
from app.models.student import Student
from app.models.subject import Subject, Topic, Unit
from app.models.test import Test
from app.services.dashboard_service import DashboardService


def _seed_student_with_mistakes(session: Session):
    s1 = Student(id=1, full_name="Student One", email="s1@example.com", hashed_password="x")
    s2 = Student(id=2, full_name="Student Two", email="s2@example.com", hashed_password="x")
    session.add(s1)
    session.add(s2)
    session.commit()

    subj = Subject(student_id=1, name="DAA", course_code="MM1001B")
    session.add(subj)
    session.commit()
    session.refresh(subj)

    unit = Unit(subject_id=subj.id, title="Unit IV: Dynamic Programming", order=4)
    session.add(unit)
    session.commit()
    session.refresh(unit)

    topic = Topic(unit_id=unit.id, title="0/1 Knapsack Problem", order=1)
    session.add(topic)
    session.commit()
    session.refresh(topic)

    test = Test(student_id=1, subject_id=subj.id, title="T1", scope="select_topics", difficulty="medium", time_limit_mins=20, total_questions=2, total_marks=10, configuration_json="{}", distribution_plan_json="{}")
    session.add(test)
    session.commit()
    session.refresh(test)

    q1 = Question(test_id=test.id, subject_id=subj.id, unit_id=unit.id, primary_topic_id=topic.id, slot_index=1, question_text="Q1", question_type="short_answer", difficulty="medium", marks=5)
    q2 = Question(test_id=test.id, subject_id=subj.id, unit_id=unit.id, primary_topic_id=topic.id, slot_index=2, question_text="Q2", question_type="short_answer", difficulty="medium", marks=5)
    session.add(q1)
    session.add(q2)
    session.commit()
    session.refresh(q1)
    session.refresh(q2)

    att = ExamAttempt(test_id=test.id, student_id=1, status="submitted", started_at=datetime.now(timezone.utc), time_limit_seconds=1200)
    session.add(att)
    session.commit()
    session.refresh(att)

    m1 = Mistake(
        student_id=1,
        subject_id=subj.id,
        test_id=test.id,
        attempt_id=att.id,
        question_id=q1.id,
        unit_id=unit.id,
        primary_topic_id=topic.id,
        question_type="short_answer",
        difficulty="medium",
        max_marks=5,
        awarded_marks=4.0,
        marks_lost=1.0,
        outcome="partial",
        mistake_type="partially_correct",
    )
    session.add(m1)
    session.commit()
    session.refresh(m1)
    return subj, unit, topic, test, q2, att, m1


def test_actionable_mistake_appears_in_revision_queue_and_deduplicates_and_isolates(session: Session):
    subj, unit, topic, test, q2, att, m1 = _seed_student_with_mistakes(session)

    ov1 = DashboardService.get_dashboard_overview(session, student_id=1)
    assert ov1.total_weak_topics == 1
    assert len(ov1.weak_topics) == 1
    assert ov1.weak_topics[0].topic_id == topic.id
    assert ov1.weak_topics[0].mistake_count == 1
    assert any("1 actionable mistake" in r for r in ov1.weak_topics[0].weak_reasons)

    # Refresh consistency: second read gives identical result
    ov1_refresh = DashboardService.get_dashboard_overview(session, student_id=1)
    assert ov1_refresh.total_weak_topics == 1
    assert ov1_refresh.weak_topics[0].topic_id == topic.id

    # Cross-student isolation: student 2 has 0 weak topics
    ov2 = DashboardService.get_dashboard_overview(session, student_id=2)
    assert ov2.total_weak_topics == 0
    assert ov2.weak_topics == []

    # Second mistake on same topic deduplicates into 1 queue entry with mistake_count=2
    m2 = Mistake(
        student_id=1,
        subject_id=subj.id,
        test_id=test.id,
        attempt_id=att.id,
        question_id=q2.id,
        unit_id=unit.id,
        primary_topic_id=topic.id,
        question_type="short_answer",
        difficulty="medium",
        max_marks=5,
        awarded_marks=2.0,
        marks_lost=3.0,
        outcome="partial",
        mistake_type="partially_correct",
    )
    session.add(m2)
    session.commit()
    ov_dup = DashboardService.get_dashboard_overview(session, student_id=1)
    assert ov_dup.total_weak_topics == 1
    assert ov_dup.weak_topics[0].mistake_count == 2

    # Resolving/removing mistakes clears queue entry cleanly
    session.delete(m1)
    session.delete(m2)
    session.commit()
    ov_resolved = DashboardService.get_dashboard_overview(session, student_id=1)
    assert ov_resolved.total_weak_topics == 0
