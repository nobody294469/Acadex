"""Weak Area Service for Phase 5E.

Responsible for:
- Aggregating historical student evaluations at the primary topic level.
- Computing accuracy, score, marks lost, mistake counts, and question breakdowns.
- Evaluating topic weakness deterministically based on centralized thresholds.
- Zero AI/LLM calls.
"""

import logging
from typing import Dict, List, Optional
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.mistake_constants import (
    MIN_EVALUATED_QUESTIONS_FOR_WEAK_AREA,
    WEAK_AREA_SCORE_PERCENTAGE_THRESHOLD,
    WEAK_AREA_MISTAKE_COUNT_THRESHOLD,
    WEAK_AREA_MARKS_LOST_PERCENTAGE_THRESHOLD,
)
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.schemas.mistake import WeakAreaTopicItem, SubjectWeakAreasResponse

logger = logging.getLogger("studiy.weak_areas")


class WeakAreaService:
    @staticmethod
    def get_subject_weak_areas(
        session: Session,
        subject_id: int,
        student_id: int
    ) -> SubjectWeakAreasResponse:
        """Deterministically aggregates topic-level performance for a student and subject.

        Calculates:
        - total questions evaluated / attempted
        - correct / partial / incorrect / unanswered counts
        - mistake count
        - marks available / obtained / lost
        - accuracy % vs score %
        - weak area qualification with explicit reasons
        - low-data topics marked with insufficient_evidence = True
        """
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

        # 1. Fetch all units and topics for this subject to establish syllabus baseline
        units = session.exec(
            select(Unit).where(Unit.subject_id == subject_id).order_by(Unit.order)
        ).all()
        unit_map = {u.id: u for u in units}

        unit_ids = list(unit_map.keys())
        topics: List[Topic] = []
        if unit_ids:
            topics = session.exec(
                select(Topic).where(Topic.unit_id.in_(unit_ids)).order_by(Topic.order)
            ).all()

        topic_map = {t.id: t for t in topics}

        # 2. Fetch all completed evaluation results for this student and subject
        # Join EvaluationResult with Test where Test.subject_id == subject_id
        eval_query = (
            select(EvaluationResult)
            .join(Test, EvaluationResult.test_id == Test.id)
            .where(
                Test.subject_id == subject_id,
                EvaluationResult.student_id == student_id,
                EvaluationResult.evaluation_status == "completed"
            )
        )
        completed_evals = [
            er for er in session.exec(eval_query).all()
            if getattr(er, "provenance", None) not in ("mock", "invalid")
        ]
        eval_result_ids = [er.id for er in completed_evals]

        # 3. Fetch all question evaluations for these completed evaluations
        q_evals: List[QuestionEvaluation] = []
        if eval_result_ids:
            q_evals = session.exec(
                select(QuestionEvaluation).where(
                    QuestionEvaluation.evaluation_result_id.in_(eval_result_ids)
                )
            ).all()

        # Batch load associated questions to map to primary_topic_id and unit_id
        q_ids = list({qe.question_id for qe in q_evals})
        questions: List[Question] = []
        if q_ids:
            questions = session.exec(
                select(Question).where(Question.id.in_(q_ids))
            ).all()
        q_obj_map = {q.id: q for q in questions}

        # 4. Aggregate data per topic_id
        # We group by primary_topic_id
        topic_stats: Dict[int, dict] = {}

        # Initialize for all known topics in syllabus
        for t in topics:
            topic_stats[t.id] = {
                "topic_id": t.id,
                "topic_title": t.title,
                "unit_id": t.unit_id,
                "unit_title": unit_map.get(t.unit_id).title if unit_map.get(t.unit_id) else f"Unit {t.unit_id}",
                "attempted": 0,
                "evaluated": 0,
                "correct": 0,
                "incorrect": 0,
                "partial": 0,
                "unanswered": 0,
                "marks_available": 0,
                "marks_obtained": 0.0,
                "marks_lost": 0.0,
            }

        # Aggregate evaluation metrics
        for qe in q_evals:
            q = q_obj_map.get(qe.question_id)
            if not q or not q.primary_topic_id:
                continue

            tid = q.primary_topic_id
            if tid not in topic_stats:
                # If topic was dynamically assigned or not in loaded list
                t_obj = session.get(Topic, tid)
                u_obj = session.get(Unit, q.unit_id) if q.unit_id else None
                topic_stats[tid] = {
                    "topic_id": tid,
                    "topic_title": t_obj.title if t_obj else f"Topic {tid}",
                    "unit_id": q.unit_id,
                    "unit_title": u_obj.title if u_obj else f"Unit {q.unit_id}",
                    "attempted": 0,
                    "evaluated": 0,
                    "correct": 0,
                    "incorrect": 0,
                    "partial": 0,
                    "unanswered": 0,
                    "marks_available": 0,
                    "marks_obtained": 0.0,
                    "marks_lost": 0.0,
                }

            stats = topic_stats[tid]
            stats["evaluated"] += 1

            if qe.outcome != "unanswered" and (qe.student_answer and qe.student_answer.strip()):
                stats["attempted"] += 1

            if qe.outcome == "correct":
                stats["correct"] += 1
            elif qe.outcome == "partial":
                stats["partial"] += 1
            elif qe.outcome == "incorrect":
                stats["incorrect"] += 1
            elif qe.outcome == "unanswered":
                stats["unanswered"] += 1
            else:
                stats["incorrect"] += 1

            stats["marks_available"] += qe.max_marks
            stats["marks_obtained"] += float(qe.awarded_marks)
            m_lost = max(0.0, float(qe.max_marks) - float(qe.awarded_marks))
            stats["marks_lost"] += m_lost

        # 5. Build WeakAreaTopicItem models and evaluate weakness deterministically
        analyzed_topics: List[WeakAreaTopicItem] = []
        weak_count = 0
        insufficient_count = 0

        for tid, s in topic_stats.items():
            evaluated = s["evaluated"]
            attempted = s["attempted"]
            correct = s["correct"]
            incorrect = s["incorrect"]
            partial = s["partial"]
            unanswered = s["unanswered"]
            mistake_count = incorrect + partial + unanswered

            marks_avail = s["marks_available"]
            marks_obt = round(s["marks_obtained"], 2)
            marks_lost = round(s["marks_lost"], 2)

            accuracy_pct = round((correct / evaluated * 100.0), 1) if evaluated > 0 else 0.0
            score_pct = round((marks_obt / marks_avail * 100.0), 1) if marks_avail > 0 else 0.0
            marks_lost_pct = round((marks_lost / marks_avail * 100.0), 1) if marks_avail > 0 else 0.0

            # Deterministic Weak Area Evaluation Rule
            reasons: List[str] = []
            is_weak = False
            insufficient = False

            if evaluated < MIN_EVALUATED_QUESTIONS_FOR_WEAK_AREA:
                insufficient = True
                insufficient_count += 1
                if evaluated == 0:
                    reasons.append("No questions evaluated yet for this topic.")
                else:
                    reasons.append(
                        f"Insufficient evidence ({evaluated} question{'s' if evaluated > 1 else ''} evaluated, minimum {MIN_EVALUATED_QUESTIONS_FOR_WEAK_AREA} required)."
                    )
            else:
                insufficient = False
                # Evaluated >= 3, check weakness criteria
                if score_pct < WEAK_AREA_SCORE_PERCENTAGE_THRESHOLD:
                    reasons.append(
                        f"Score percentage ({score_pct:.1f}%) is below {WEAK_AREA_SCORE_PERCENTAGE_THRESHOLD}%."
                    )
                if mistake_count >= WEAK_AREA_MISTAKE_COUNT_THRESHOLD:
                    reasons.append(
                        f"{mistake_count} mistakes recorded (threshold: >= {WEAK_AREA_MISTAKE_COUNT_THRESHOLD})."
                    )
                if marks_lost_pct >= WEAK_AREA_MARKS_LOST_PERCENTAGE_THRESHOLD:
                    reasons.append(
                        f"Marks lost ({marks_lost_pct:.1f}%) is at or above {WEAK_AREA_MARKS_LOST_PERCENTAGE_THRESHOLD}%."
                    )

                if reasons:
                    is_weak = True
                    weak_count += 1

            analyzed_topics.append(
                WeakAreaTopicItem(
                    topic_id=tid,
                    topic_title=s["topic_title"],
                    unit_id=s["unit_id"],
                    unit_title=s["unit_title"],
                    total_questions_attempted=attempted,
                    total_questions_evaluated=evaluated,
                    correct_count=correct,
                    incorrect_count=incorrect,
                    partial_count=partial,
                    unanswered_count=unanswered,
                    mistake_count=mistake_count,
                    total_marks_available=marks_avail,
                    total_marks_obtained=marks_obt,
                    total_marks_lost=marks_lost,
                    accuracy_percentage=accuracy_pct,
                    score_percentage=score_pct,
                    marks_lost_percentage=marks_lost_pct,
                    is_weak_area=is_weak,
                    insufficient_evidence=insufficient,
                    reasons=reasons
                )
            )

        # Sort topics: weak areas first, then by unit and topic order
        analyzed_topics.sort(
            key=lambda t: (not t.is_weak_area, t.insufficient_evidence, t.unit_id, t.topic_id)
        )

        return SubjectWeakAreasResponse(
            subject_id=subject.id,
            subject_name=subject.name,
            total_topics_analyzed=len(analyzed_topics),
            weak_areas_count=weak_count,
            insufficient_evidence_count=insufficient_count,
            topics=analyzed_topics
        )
