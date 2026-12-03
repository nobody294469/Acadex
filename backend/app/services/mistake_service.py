"""Mistake Service for Phase 5E.

Responsible for:
- Synchronizing/reconciling mistake records from completed exam evaluations.
- Preserving evaluation snapshots for historical resilience.
- Deterministic mistake classification (incorrect, partially_correct, unanswered).
- Retrieving and filtering mistake lists and individual mistake details.
- Strict student and subject data isolation.
- Zero AI calls.
"""

import json
import logging
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.mistake_constants import MistakeType
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.models.mistake import Mistake
from app.schemas.mistake import (
    MistakeRead,
    MistakeListItem,
    MistakeSyncResponse,
    MistakeBankTopicItem,
    MistakeBankResponse,
)

logger = logging.getLogger("studiy.mistakes")


class MistakeService:
    @staticmethod
    def sync_mistakes_for_attempt(
        session: Session,
        attempt_id: int,
        student_id: int
    ) -> MistakeSyncResponse:
        """Synchronizes and reconciles mistake records for a completed attempt evaluation.

        Enforces:
        - Attempt must belong to authenticated student.
        - Attempt must be submitted or auto_submitted.
        - Attempt evaluation_status must be 'completed'.
        - Idempotent: updates existing mistakes without duplicates.
        - Zero mistakes created for 'correct' outcomes.
        - Zero LLM calls.
        """
        attempt = session.get(ExamAttempt, attempt_id)
        if not attempt:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Exam attempt not found."
            )
        if attempt.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this exam attempt."
            )

        if attempt.status not in ("submitted", "auto_submitted"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot sync mistakes for attempt with status '{attempt.status}'. Attempt must be submitted."
            )

        if attempt.evaluation_status != "completed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Evaluation is not completed (current status: '{attempt.evaluation_status}')."
            )

        test = session.get(Test, attempt.test_id)
        if not test:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Associated test not found."
            )

        # Load question evaluations for this attempt
        q_evals = session.exec(
            select(QuestionEvaluation).where(QuestionEvaluation.attempt_id == attempt.id)
        ).all()

        if not q_evals:
            return MistakeSyncResponse(
                attempt_id=attempt.id,
                synced_mistakes_count=0,
                message="No question evaluations found for this attempt."
            )

        # Fetch all questions referenced by the evaluations
        question_ids = [qe.question_id for qe in q_evals]
        questions = session.exec(
            select(Question).where(Question.id.in_(question_ids))
        ).all()
        q_map = {q.id: q for q in questions}

        # Load any existing mistakes for this attempt for reconciliation
        existing_mistakes = session.exec(
            select(Mistake).where(Mistake.attempt_id == attempt.id)
        ).all()
        existing_map = {m.question_id: m for m in existing_mistakes}

        synced_count = 0
        now = datetime.now(timezone.utc)

        try:
            for qe in q_evals:
                q = q_map.get(qe.question_id)
                if not q:
                    continue

                # Invariant: Correct answers do NOT produce mistake records
                if qe.outcome == "correct":
                    # If a mistake previously existed for this question in this attempt, remove it
                    if qe.question_id in existing_map:
                        session.delete(existing_map[qe.question_id])
                    continue

                # Determine mistake type deterministically
                if qe.outcome == "incorrect":
                    m_type = MistakeType.INCORRECT
                elif qe.outcome == "partial":
                    m_type = MistakeType.PARTIALLY_CORRECT
                elif qe.outcome == "unanswered":
                    m_type = MistakeType.UNANSWERED
                else:
                    m_type = MistakeType.INCORRECT

                marks_lost = round(max(0.0, float(qe.max_marks) - float(qe.awarded_marks)), 2)

                reference_snapshot = (
                    q.correct_answer if q.question_type in ("short_answer", "long_answer") else None
                )
                correct_snapshot = (
                    q.correct_answer if q.question_type not in ("short_answer", "long_answer") else None
                )

                existing_mistake = existing_map.get(qe.question_id)
                if existing_mistake:
                    # Update existing record
                    existing_mistake.max_marks = qe.max_marks
                    existing_mistake.awarded_marks = qe.awarded_marks
                    existing_mistake.marks_lost = marks_lost
                    existing_mistake.outcome = qe.outcome
                    existing_mistake.mistake_type = m_type.value
                    existing_mistake.student_answer = qe.student_answer
                    existing_mistake.correct_answer_snapshot = correct_snapshot
                    existing_mistake.reference_answer_snapshot = reference_snapshot
                    existing_mistake.explanation_snapshot = q.explanation
                    existing_mistake.missing_points_json = qe.missing_points_json
                    existing_mistake.feedback_snapshot = qe.feedback
                    existing_mistake.source_evaluation_id = qe.id
                    existing_mistake.updated_at = now
                    session.add(existing_mistake)
                    synced_count += 1
                else:
                    # Create new mistake record
                    new_mistake = Mistake(
                        student_id=student_id,
                        subject_id=test.subject_id,
                        test_id=test.id,
                        attempt_id=attempt.id,
                        question_id=q.id,
                        unit_id=q.unit_id,
                        primary_topic_id=q.primary_topic_id,
                        source_evaluation_id=qe.id,
                        question_type=q.question_type,
                        difficulty=q.difficulty,
                        max_marks=qe.max_marks,
                        awarded_marks=qe.awarded_marks,
                        marks_lost=marks_lost,
                        outcome=qe.outcome,
                        mistake_type=m_type.value,
                        student_answer=qe.student_answer,
                        correct_answer_snapshot=correct_snapshot,
                        reference_answer_snapshot=reference_snapshot,
                        explanation_snapshot=q.explanation,
                        missing_points_json=qe.missing_points_json,
                        feedback_snapshot=qe.feedback,
                        created_at=now,
                        updated_at=now
                    )
                    session.add(new_mistake)
                    synced_count += 1

            session.commit()
            return MistakeSyncResponse(
                attempt_id=attempt.id,
                synced_mistakes_count=synced_count,
                message=f"Successfully synchronized {synced_count} mistake records."
            )
        except Exception as e:
            session.rollback()
            logger.error(
                "Transaction rolled back: mistake synchronization failed for attempt_id=%d: %s",
                attempt.id,
                type(e).__name__
            )
            raise

    @staticmethod
    def get_subject_mistakes(
        session: Session,
        subject_id: int,
        student_id: int,
        unit_id: Optional[int] = None,
        topic_id: Optional[int] = None,
        mistake_type: Optional[str] = None,
        question_type: Optional[str] = None
    ) -> List[MistakeListItem]:
        """Lists student mistakes for a given subject with optional filters."""
        subject = session.get(Subject, subject_id)
        if not subject:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Subject not found."
            )
        if subject.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this subject."
            )

        query = select(Mistake).where(
            Mistake.subject_id == subject_id,
            Mistake.student_id == student_id
        )

        if unit_id:
            query = query.where(Mistake.unit_id == unit_id)
        if topic_id:
            query = query.where(Mistake.primary_topic_id == topic_id)
        if mistake_type:
            query = query.where(Mistake.mistake_type == mistake_type)
        if question_type:
            query = query.where(Mistake.question_type == question_type)

        query = query.order_by(Mistake.created_at.desc())
        mistakes = session.exec(query).all()

        if not mistakes:
            return []

        # Batch load contextual objects
        unit_ids = list({m.unit_id for m in mistakes})
        topic_ids = list({m.primary_topic_id for m in mistakes})
        test_ids = list({m.test_id for m in mistakes})
        q_ids = list({m.question_id for m in mistakes})

        units = session.exec(select(Unit).where(Unit.id.in_(unit_ids))).all()
        unit_map = {u.id: u.title for u in units}

        topics = session.exec(select(Topic).where(Topic.id.in_(topic_ids))).all()
        topic_map = {t.id: t.title for t in topics}

        tests = session.exec(select(Test).where(Test.id.in_(test_ids))).all()
        test_map = {t.id: t.title for t in tests}

        questions = session.exec(select(Question).where(Question.id.in_(q_ids))).all()
        q_map = {q.id: q.question_text for q in questions}

        items: List[MistakeListItem] = []
        for m in mistakes:
            items.append(
                MistakeListItem(
                    id=m.id,
                    student_id=m.student_id,
                    subject_id=m.subject_id,
                    test_id=m.test_id,
                    attempt_id=m.attempt_id,
                    question_id=m.question_id,
                    unit_id=m.unit_id,
                    primary_topic_id=m.primary_topic_id,
                    unit_title=unit_map.get(m.unit_id),
                    topic_title=topic_map.get(m.primary_topic_id),
                    test_title=test_map.get(m.test_id),
                    question_text=q_map.get(m.question_id),
                    question_type=m.question_type,
                    difficulty=m.difficulty,
                    max_marks=m.max_marks,
                    awarded_marks=m.awarded_marks,
                    marks_lost=m.marks_lost,
                    outcome=m.outcome,
                    mistake_type=MistakeType(m.mistake_type),
                    feedback_snapshot=m.feedback_snapshot,
                    created_at=m.created_at
                )
            )

        return items

    @classmethod
    def get_mistake_bank(
        cls,
        session: Session,
        subject_id: int,
        student_id: int
    ) -> MistakeBankResponse:
        """Aggregates all student mistakes for a subject into a topic-centric Mistake Bank."""
        all_mistakes = cls.get_subject_mistakes(session, subject_id, student_id)
        if not all_mistakes:
            return MistakeBankResponse(
                subject_id=subject_id,
                total_mistakes=0,
                total_topics_affected=0,
                topics=[]
            )

        topics_dict = {}
        for m in all_mistakes:
            tid = m.primary_topic_id
            if tid not in topics_dict:
                topics_dict[tid] = {
                    "topic_id": tid,
                    "topic_title": m.topic_title or f"Topic #{tid}",
                    "unit_id": m.unit_id,
                    "unit_title": m.unit_title or f"Unit #{m.unit_id}",
                    "mistakes": [],
                    "test_ids": set(),
                    "latest_date": m.created_at,
                }
            topics_dict[tid]["mistakes"].append(m)
            topics_dict[tid]["test_ids"].add(m.test_id)
            if m.created_at > topics_dict[tid]["latest_date"]:
                topics_dict[tid]["latest_date"] = m.created_at

        topic_items = []
        for tid, data in topics_dict.items():
            topic_items.append(
                MistakeBankTopicItem(
                    topic_id=data["topic_id"],
                    topic_title=data["topic_title"],
                    unit_id=data["unit_id"],
                    unit_title=data["unit_title"],
                    mistake_count=len(data["mistakes"]),
                    tests_count=len(data["test_ids"]),
                    last_mistake_at=data["latest_date"],
                    mistakes=data["mistakes"],
                )
            )

        # Sort by mistake_count desc, then latest date desc
        topic_items.sort(key=lambda x: (x.mistake_count, x.last_mistake_at), reverse=True)

        return MistakeBankResponse(
            subject_id=subject_id,
            total_mistakes=len(all_mistakes),
            total_topics_affected=len(topic_items),
            topics=topic_items,
        )

    @staticmethod
    def get_mistake_detail(
        session: Session,
        mistake_id: int,
        student_id: int
    ) -> MistakeRead:
        """Retrieves full mistake detail including snapshots, missing points, and context."""
        mistake = session.get(Mistake, mistake_id)
        if not mistake:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Mistake not found."
            )
        if mistake.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this mistake."
            )

        # Context lookups
        subject = session.get(Subject, mistake.subject_id)
        unit = session.get(Unit, mistake.unit_id)
        topic = session.get(Topic, mistake.primary_topic_id)
        test = session.get(Test, mistake.test_id)
        question = session.get(Question, mistake.question_id)

        missing_pts: List[str] = []
        if mistake.missing_points_json:
            try:
                missing_pts = json.loads(mistake.missing_points_json)
            except Exception:
                missing_pts = []

        return MistakeRead(
            id=mistake.id,
            student_id=mistake.student_id,
            subject_id=mistake.subject_id,
            test_id=mistake.test_id,
            attempt_id=mistake.attempt_id,
            question_id=mistake.question_id,
            unit_id=mistake.unit_id,
            primary_topic_id=mistake.primary_topic_id,
            source_evaluation_id=mistake.source_evaluation_id,
            question_type=mistake.question_type,
            difficulty=mistake.difficulty,
            max_marks=mistake.max_marks,
            awarded_marks=mistake.awarded_marks,
            marks_lost=mistake.marks_lost,
            outcome=mistake.outcome,
            mistake_type=MistakeType(mistake.mistake_type),
            student_answer=mistake.student_answer,
            correct_answer_snapshot=mistake.correct_answer_snapshot,
            reference_answer_snapshot=mistake.reference_answer_snapshot,
            explanation_snapshot=mistake.explanation_snapshot,
            missing_points=missing_pts,
            feedback_snapshot=mistake.feedback_snapshot,
            subject_name=subject.name if subject else None,
            unit_title=unit.title if unit else None,
            topic_title=topic.title if topic else None,
            test_title=test.title if test else None,
            question_text=question.question_text if question else None,
            created_at=mistake.created_at,
            updated_at=mistake.updated_at
        )
