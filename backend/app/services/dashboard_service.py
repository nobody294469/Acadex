"""Intelligent Student Dashboard Service for Phase 7.3.

Aggregates subject/unit/topic progress, continue-learning intelligence,
evidence-based weak-topic alerts, deterministic study recommendations,
exam performance analytics, and activity timelines with zero AI/LLM calls.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.mistake_constants import (
    MIN_EVALUATED_QUESTIONS_FOR_WEAK_AREA,
    WEAK_AREA_SCORE_PERCENTAGE_THRESHOLD,
    WEAK_AREA_MISTAKE_COUNT_THRESHOLD,
    WEAK_AREA_MARKS_LOST_PERCENTAGE_THRESHOLD,
)
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.learning import LearningSession
from app.models.note import Note
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.models.mistake import Mistake
from app.models.revision import RevisionSession
from app.models.progress import StudentActivity, TopicProgress, TopicLearningStatus
from app.schemas.dashboard import (
    ActivityTimelineItem,
    ContinueLearningItem,
    DashboardOverviewResponse,
    ExamAnalyticsSummary,
    PaginatedActivityResponse,
    RecentExamPoint,
    StudyRecommendationItem,
    SubjectProgressSummary,
    TopicProgressItem,
    UnitProgressSummary,
    WeakTopicAlertItem,
)

COVERED_STATUSES = {
    TopicLearningStatus.EXPLICITLY_STUDIED,
    TopicLearningStatus.PRACTICED,
    TopicLearningStatus.NEEDS_REVISION,
    TopicLearningStatus.DEMONSTRATED_PROFICIENCY,
}


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class DashboardService:
    @staticmethod
    def get_dashboard_overview(
        session: Session,
        student_id: int,
    ) -> DashboardOverviewResponse:
        student = session.get(Student, student_id)
        if not student:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

        subjects = session.exec(
            select(Subject).where(Subject.student_id == student_id).order_by(Subject.created_at.desc())
        ).all()
        subject_map = {s.id: s for s in subjects}
        subject_ids = list(subject_map.keys())

        units: List[Unit] = []
        topics: List[Topic] = []
        if subject_ids:
            units = session.exec(
                select(Unit).where(Unit.subject_id.in_(subject_ids)).order_by(Unit.order)
            ).all()
        unit_map = {u.id: u for u in units}
        unit_ids = list(unit_map.keys())
        if unit_ids:
            topics = session.exec(
                select(Topic).where(Topic.unit_id.in_(unit_ids)).order_by(Topic.order)
            ).all()
        topic_map = {t.id: t for t in topics}

        # Batch-load progress & activity signals for this student
        tp_rows = session.exec(
            select(TopicProgress).where(TopicProgress.student_id == student_id)
        ).all()
        tp_map: Dict[int, TopicProgress] = {tp.topic_id: tp for tp in tp_rows}

        learn_sessions = session.exec(
            select(LearningSession).where(LearningSession.student_id == student_id)
        ).all()
        learn_by_topic: Dict[int, LearningSession] = {}
        for ls in learn_sessions:
            prev = learn_by_topic.get(ls.topic_id)
            if not prev or (_as_utc(ls.updated_at) or datetime.min.replace(tzinfo=timezone.utc)) > (_as_utc(prev.updated_at) or datetime.min.replace(tzinfo=timezone.utc)):
                learn_by_topic[ls.topic_id] = ls

        notes = session.exec(
            select(Note).where(Note.student_id == student_id)
        ).all()
        notes_by_topic: Dict[int, Note] = {}
        for n in notes:
            if n.topic_id:
                prev = notes_by_topic.get(n.topic_id)
                if not prev or (_as_utc(n.updated_at) or datetime.min.replace(tzinfo=timezone.utc)) > (_as_utc(prev.updated_at) or datetime.min.replace(tzinfo=timezone.utc)):
                    notes_by_topic[n.topic_id] = n

        revisions = session.exec(
            select(RevisionSession).where(RevisionSession.student_id == student_id)
        ).all()
        rev_by_topic: Dict[int, RevisionSession] = {}
        completed_rev_time_by_topic: Dict[int, datetime] = {}
        in_progress_revisions: List[RevisionSession] = []
        for rev in revisions:
            if rev.status == "in_progress":
                in_progress_revisions.append(rev)
            prev = rev_by_topic.get(rev.topic_id)
            if not prev or (_as_utc(rev.updated_at) or datetime.min.replace(tzinfo=timezone.utc)) > (_as_utc(prev.updated_at) or datetime.min.replace(tzinfo=timezone.utc)):
                rev_by_topic[rev.topic_id] = rev
            if rev.status == "completed" and rev.completed_at:
                c_dt = _as_utc(rev.completed_at)
                prev_c = completed_rev_time_by_topic.get(rev.topic_id)
                if c_dt and (not prev_c or c_dt > prev_c):
                    completed_rev_time_by_topic[rev.topic_id] = c_dt

        # Batch-load tests, attempts, evaluations, questions, and mistakes
        tests = session.exec(
            select(Test).where(Test.student_id == student_id, Test.is_archived == False)
        ).all()
        test_map = {t.id: t for t in tests}

        attempts = session.exec(
            select(ExamAttempt).where(ExamAttempt.student_id == student_id)
        ).all()
        in_progress_attempts = [
            a for a in attempts
            if a.status in ("in_progress", "paused") and a.test_id in test_map
        ]

        all_eval_results = session.exec(
            select(EvaluationResult).where(
                EvaluationResult.student_id == student_id,
                EvaluationResult.evaluation_status == "completed",
            ).order_by(EvaluationResult.evaluated_at.desc())
        ).all()
        invalid_attempt_ids = {
            er.attempt_id
            for er in all_eval_results
            if getattr(er, "provenance", None) in ("mock", "invalid")
        }
        eval_results = [
            er for er in all_eval_results
            if getattr(er, "provenance", None) not in ("mock", "invalid")
        ]
        eval_map = {er.id: er for er in eval_results}
        eval_ids = list(eval_map.keys())

        q_evals: List[QuestionEvaluation] = []
        if eval_ids:
            q_evals = session.exec(
                select(QuestionEvaluation).where(
                    QuestionEvaluation.evaluation_result_id.in_(eval_ids)
                )
            ).all()

        q_ids = list({qe.question_id for qe in q_evals})
        q_map: Dict[int, Question] = {}
        if q_ids:
            questions = session.exec(select(Question).where(Question.id.in_(q_ids))).all()
            q_map = {q.id: q for q in questions}

        mistakes = session.exec(
            select(Mistake).where(Mistake.student_id == student_id)
        ).all()
        mistakes_by_subject: Dict[int, int] = {}
        mistakes_by_topic: Dict[int, List[Mistake]] = {}
        for m in mistakes:
            if m.attempt_id is not None and m.attempt_id in invalid_attempt_ids:
                continue
            mistakes_by_subject[m.subject_id] = mistakes_by_subject.get(m.subject_id, 0) + 1
            mistakes_by_topic.setdefault(m.primary_topic_id, []).append(m)

        # Aggregate evaluation stats per topic
        topic_eval_stats: Dict[int, Dict[str, object]] = {}
        for qe in q_evals:
            q = q_map.get(qe.question_id)
            er = eval_map.get(qe.evaluation_result_id)
            if not q or not er or q.primary_topic_id not in topic_map:
                continue
            tid = q.primary_topic_id
            st = topic_eval_stats.setdefault(
                tid,
                {
                    "total_q": 0,
                    "correct": 0,
                    "mistake_count": 0,
                    "max_marks": 0.0,
                    "awarded_marks": 0.0,
                    "latest_eval_at": None,
                },
            )
            st["total_q"] = int(st["total_q"]) + 1
            st["max_marks"] = float(st["max_marks"]) + float(qe.max_marks)
            st["awarded_marks"] = float(st["awarded_marks"]) + float(qe.awarded_marks)
            if qe.outcome == "correct":
                st["correct"] = int(st["correct"]) + 1
            elif qe.outcome in ("incorrect", "partial", "unanswered"):
                st["mistake_count"] = int(st["mistake_count"]) + 1
            ev_dt = _as_utc(er.evaluated_at)
            if ev_dt and (st["latest_eval_at"] is None or ev_dt > st["latest_eval_at"]):
                st["latest_eval_at"] = ev_dt

        # Build TopicProgressItem, UnitProgressSummary, SubjectProgressSummary
        units_by_subject: Dict[int, List[Unit]] = {}
        for u in units:
            units_by_subject.setdefault(u.subject_id, []).append(u)
        topics_by_unit: Dict[int, List[Topic]] = {}
        for t in topics:
            topics_by_unit.setdefault(t.unit_id, []).append(t)

        subject_summaries: List[SubjectProgressSummary] = []
        weak_topic_alerts: List[WeakTopicAlertItem] = []
        all_topic_items: List[TopicProgressItem] = []

        total_topics_all = 0
        studied_topics_all = 0
        total_eval_marks_avail = 0.0
        total_eval_marks_obtained = 0.0

        for subj in subjects:
            subj_units = units_by_subject.get(subj.id, [])
            unit_summaries: List[UnitProgressSummary] = []
            s_total_topics = 0
            s_studied = 0
            s_practiced = 0
            s_proficient = 0
            s_needs_rev = 0
            s_not_started = 0
            s_marks_avail = 0.0
            s_marks_obt = 0.0
            s_weak_count = 0
            s_last_act: Optional[datetime] = None

            for unit in subj_units:
                u_topics = topics_by_unit.get(unit.id, [])
                topic_items: List[TopicProgressItem] = []
                u_studied = 0
                u_practiced = 0
                u_proficient = 0
                u_needs_rev = 0
                u_not_started = 0
                u_marks_avail = 0.0
                u_marks_obt = 0.0

                for top in u_topics:
                    tp = tp_map.get(top.id)
                    ls = learn_by_topic.get(top.id)
                    nt = notes_by_topic.get(top.id)
                    rv = rev_by_topic.get(top.id)
                    ev = topic_eval_stats.get(top.id)

                    has_ls = (tp.has_learning_session if tp else False) or (ls is not None)
                    has_nt = (tp.has_notes if tp else False) or (nt is not None)
                    has_rv = (tp.has_revision if tp else False) or (rv is not None)
                    is_marked = tp.is_marked_studied if tp else False

                    eval_q = int(ev["total_q"]) if ev else 0
                    max_m = float(ev["max_marks"]) if ev else 0.0
                    obt_m = float(ev["awarded_marks"]) if ev else 0.0
                    correct_q = int(ev["correct"]) if ev else 0
                    mistake_cnt = int(ev["mistake_count"]) if ev else 0
                    latest_eval_at: Optional[datetime] = ev["latest_eval_at"] if ev else None

                    has_assess = eval_q > 0
                    score_pct = round((obt_m / max_m) * 100.0, 1) if max_m > 0 else None
                    acc_pct = round((correct_q / eval_q) * 100.0, 1) if eval_q > 0 else None
                    marks_lost_pct = round(((max_m - obt_m) / max_m) * 100.0, 1) if max_m > 0 else 0.0

                    # Weak topic evaluation matching WeakAreaService thresholds + actionable mistakes
                    is_weak = False
                    weak_reasons: List[str] = []
                    topic_mistakes = mistakes_by_topic.get(top.id, [])
                    mistake_cnt = max(mistake_cnt, len(topic_mistakes))
                    if topic_mistakes:
                        is_weak = True
                        total_lost = round(sum(float(m.marks_lost) for m in topic_mistakes), 1)
                        weak_reasons.append(
                            f"{len(topic_mistakes)} actionable mistake{'s' if len(topic_mistakes) != 1 else ''} ({total_lost} marks lost)"
                        )
                        if latest_eval_at is None:
                            m_dates = [_as_utc(m.created_at) for m in topic_mistakes if m.created_at is not None]
                            latest_eval_at = max(m_dates) if m_dates else None

                    if eval_q >= MIN_EVALUATED_QUESTIONS_FOR_WEAK_AREA:
                        if score_pct is not None and score_pct < WEAK_AREA_SCORE_PERCENTAGE_THRESHOLD:
                            is_weak = True
                            weak_reasons.append(f"Score {score_pct}% is below {WEAK_AREA_SCORE_PERCENTAGE_THRESHOLD}%")
                        if mistake_cnt >= WEAK_AREA_MISTAKE_COUNT_THRESHOLD and not topic_mistakes:
                            is_weak = True
                            weak_reasons.append(f"{mistake_cnt} mistakes recorded")
                        if marks_lost_pct >= WEAK_AREA_MARKS_LOST_PERCENTAGE_THRESHOLD:
                            is_weak = True
                            weak_reasons.append(f"{marks_lost_pct}% marks lost")

                    last_rev_at = _as_utc(tp.last_revised_at if tp else None) or completed_rev_time_by_topic.get(top.id)
                    revised_since = bool(
                        is_weak and last_rev_at and latest_eval_at and last_rev_at > latest_eval_at
                    )

                    # Evidence level (never fabricate mastery from generated/opened content)
                    if eval_q == 0 and not topic_mistakes:
                        evidence_level = "unassessed"
                    elif eval_q >= MIN_EVALUATED_QUESTIONS_FOR_WEAK_AREA or bool(topic_mistakes):
                        evidence_level = "assessed"
                    else:
                        evidence_level = "insufficient_evidence"

                    # Lightweight explainable spaced-revision check
                    now_utc = datetime.now(timezone.utc)
                    revision_due = False
                    revision_due_reason: Optional[str] = None
                    if is_weak and not revised_since:
                        revision_due = True
                        revision_due_reason = "Identified as weak area with no revision since last evaluation."
                    elif (has_assess or is_marked) and (
                        (last_rev_at is None and latest_eval_at is not None and (now_utc - latest_eval_at) >= timedelta(days=7))
                        or (last_rev_at is not None and (now_utc - last_rev_at) >= timedelta(days=7))
                    ):
                        revision_due = True
                        revision_due_reason = "Last revised or assessed more than 7 days ago."

                    # Improvement tracking across evaluations/revisions
                    if is_weak and revised_since:
                        improvement_status = "needs_retest"
                    elif is_weak:
                        improvement_status = "needs_revision"
                    elif has_assess and last_rev_at and (score_pct or 0.0) >= 70.0 and not topic_mistakes:
                        improvement_status = "improved"
                    elif has_assess:
                        improvement_status = "stable"
                    else:
                        improvement_status = "not_applicable"

                    # Derive effective learning status
                    if tp:
                        l_status = tp.learning_status
                    elif has_assess:
                        l_status = (
                            TopicLearningStatus.NEEDS_REVISION
                            if is_weak
                            else (
                                TopicLearningStatus.DEMONSTRATED_PROFICIENCY
                                if (eval_q >= 3 and (score_pct or 0.0) >= 70.0)
                                else TopicLearningStatus.PRACTICED
                            )
                        )
                    elif has_ls or has_nt or has_rv:
                        l_status = TopicLearningStatus.IN_PROGRESS
                    else:
                        l_status = TopicLearningStatus.NOT_STARTED

                    if is_weak and l_status != TopicLearningStatus.NEEDS_REVISION:
                        l_status = TopicLearningStatus.NEEDS_REVISION

                    last_act_candidates = [
                        _as_utc(tp.last_activity_at if tp else None),
                        _as_utc(ls.updated_at if ls else None),
                        _as_utc(nt.updated_at if nt else None),
                        _as_utc(rv.updated_at if rv else None),
                        latest_eval_at,
                    ]
                    valid_acts = [d for d in last_act_candidates if d is not None]
                    last_act = max(valid_acts) if valid_acts else None
                    if last_act and (s_last_act is None or last_act > s_last_act):
                        s_last_act = last_act

                    t_item = TopicProgressItem(
                        topic_id=top.id,
                        unit_id=unit.id,
                        subject_id=subj.id,
                        title=top.title,
                        order=top.order,
                        learning_status=l_status,
                        is_marked_studied=is_marked,
                        marked_studied_at=_as_utc(tp.marked_studied_at if tp else None),
                        has_learning_session=has_ls,
                        has_notes=has_nt,
                        has_revision=has_rv,
                        has_assessments=has_assess,
                        total_evaluated_questions=eval_q,
                        accuracy_percentage=acc_pct,
                        score_percentage=score_pct,
                        mistake_count=mistake_cnt,
                        is_weak=is_weak,
                        revised_since_weak_eval=revised_since,
                        evidence_level=evidence_level,
                        revision_due=revision_due,
                        revision_due_reason=revision_due_reason,
                        improvement_status=improvement_status,
                        last_revised_at=last_rev_at,
                        last_activity_at=last_act,
                    )
                    topic_items.append(t_item)
                    all_topic_items.append(t_item)

                    if l_status in COVERED_STATUSES:
                        u_studied += 1
                    if l_status == TopicLearningStatus.PRACTICED:
                        u_practiced += 1
                    elif l_status == TopicLearningStatus.DEMONSTRATED_PROFICIENCY:
                        u_proficient += 1
                    elif l_status == TopicLearningStatus.NEEDS_REVISION:
                        u_needs_rev += 1
                    elif l_status == TopicLearningStatus.NOT_STARTED:
                        u_not_started += 1

                    u_marks_avail += max_m
                    u_marks_obt += obt_m

                    if is_weak:
                        s_weak_count += 1
                        weak_topic_alerts.append(
                            WeakTopicAlertItem(
                                topic_id=top.id,
                                topic_title=top.title,
                                unit_id=unit.id,
                                unit_title=unit.title,
                                subject_id=subj.id,
                                subject_name=subj.name,
                                score_percentage=score_pct or 0.0,
                                accuracy_percentage=acc_pct or 0.0,
                                mistake_count=mistake_cnt,
                                total_evaluated_questions=eval_q,
                                weak_reasons=weak_reasons,
                                revised_since_weak_eval=revised_since,
                                recommended_action="Retest topic to verify improvement" if revised_since else "Start targeted revision",
                            )
                        )

                u_total = len(u_topics)
                u_cov = round((u_studied / u_total) * 100.0, 1) if u_total > 0 else 0.0
                u_has_assess = u_marks_avail > 0
                u_prof = round((u_marks_obt / u_marks_avail) * 100.0, 1) if u_has_assess else None

                unit_summaries.append(
                    UnitProgressSummary(
                        unit_id=unit.id,
                        subject_id=subj.id,
                        title=unit.title,
                        order=unit.order,
                        total_topics=u_total,
                        studied_topics=u_studied,
                        practiced_topics=u_practiced,
                        proficient_topics=u_proficient,
                        needs_revision_topics=u_needs_rev,
                        not_started_topics=u_not_started,
                        coverage_percentage=u_cov,
                        has_assessments=u_has_assess,
                        assessment_proficiency_percentage=u_prof,
                        topics=topic_items,
                    )
                )

                s_total_topics += u_total
                s_studied += u_studied
                s_practiced += u_practiced
                s_proficient += u_proficient
                s_needs_rev += u_needs_rev
                s_not_started += u_not_started
                s_marks_avail += u_marks_avail
                s_marks_obt += u_marks_obt

            s_cov = round((s_studied / s_total_topics) * 100.0, 1) if s_total_topics > 0 else 0.0
            s_has_assess = s_marks_avail > 0
            s_prof = round((s_marks_obt / s_marks_avail) * 100.0, 1) if s_has_assess else None
            completed_tests_cnt = sum(
                1 for er in eval_results if er.test_id in test_map and test_map[er.test_id].subject_id == subj.id
            )

            s_assessed_topics = sum(
                1 for u in unit_summaries for t in u.topics if t.evidence_level == "assessed"
            )
            s_unassessed_topics = max(0, s_total_topics - s_assessed_topics)
            s_due_rev_topics = sum(
                1 for u in unit_summaries for t in u.topics if t.revision_due
            )
            s_incomplete_resources = sum(
                1
                for u in unit_summaries
                for t in u.topics
                if (t.has_learning_session or t.has_notes or t.has_revision)
                and not (t.has_learning_session and t.has_notes and t.has_revision)
            )
            subj_topic_items = [t for u in unit_summaries for t in u.topics]
            subj_weak_alerts = [w for w in weak_topic_alerts if w.subject_id == subj.id]
            subj_recs = DashboardService._build_recommendations(
                subjects=[subj],
                in_progress_attempts=[
                    att for att in in_progress_attempts
                    if att.test_id in test_map and test_map[att.test_id].subject_id == subj.id
                ],
                test_map=test_map,
                subject_map={subj.id: subj},
                weak_topic_alerts=subj_weak_alerts,
                all_topic_items=subj_topic_items,
                unit_map=unit_map,
            )

            subject_summaries.append(
                SubjectProgressSummary(
                    subject_id=subj.id,
                    name=subj.name,
                    description=subj.description,
                    total_units=len(subj_units),
                    total_topics=s_total_topics,
                    studied_topics=s_studied,
                    practiced_topics=s_practiced,
                    proficient_topics=s_proficient,
                    needs_revision_topics=s_needs_rev,
                    not_started_topics=s_not_started,
                    coverage_percentage=s_cov,
                    has_assessments=s_has_assess,
                    assessment_proficiency_percentage=s_prof,
                    completed_tests_count=completed_tests_cnt,
                    weak_topics_count=s_weak_count,
                    open_mistakes_count=mistakes_by_subject.get(subj.id, 0),
                    assessed_topics_count=s_assessed_topics,
                    unassessed_topics_count=s_unassessed_topics,
                    topics_due_for_revision_count=s_due_rev_topics,
                    incomplete_resources_count=s_incomplete_resources,
                    last_activity_at=s_last_act,
                    units=unit_summaries,
                    recommendations=subj_recs,
                )
            )

            total_topics_all += s_total_topics
            studied_topics_all += s_studied
            total_eval_marks_avail += s_marks_avail
            total_eval_marks_obtained += s_marks_obt

        # Sort weak topics by lowest score first
        weak_topic_alerts.sort(key=lambda w: (w.revised_since_weak_eval, w.score_percentage))

        # Exam Analytics
        exam_analytics = DashboardService._build_exam_analytics(
            eval_results=eval_results,
            attempts=attempts,
            test_map=test_map,
            subject_map=subject_map,
        )

        # Recent Activity (top 15)
        recent_activity = DashboardService.get_paginated_activity(
            session=session, student_id=student_id, limit=15, offset=0
        ).items

        # Continue Learning Intelligence
        continue_learning = DashboardService._build_continue_learning(
            in_progress_attempts=in_progress_attempts,
            in_progress_revisions=in_progress_revisions,
            recent_activity=recent_activity,
            subjects=subjects,
            subject_map=subject_map,
            unit_map=unit_map,
            topic_map=topic_map,
            test_map=test_map,
            all_topic_items=all_topic_items,
        )

        # Deterministic Study Recommendations
        recommendations = DashboardService._build_recommendations(
            subjects=subjects,
            in_progress_attempts=in_progress_attempts,
            test_map=test_map,
            subject_map=subject_map,
            weak_topic_alerts=weak_topic_alerts,
            all_topic_items=all_topic_items,
            unit_map=unit_map,
        )

        overall_cov = round((studied_topics_all / total_topics_all) * 100.0, 1) if total_topics_all > 0 else 0.0
        has_any_assess = total_eval_marks_avail > 0
        overall_assess = round((total_eval_marks_obtained / total_eval_marks_avail) * 100.0, 1) if has_any_assess else None

        return DashboardOverviewResponse(
            student_name=student.full_name,
            total_subjects=len(subjects),
            total_topics=total_topics_all,
            studied_topics=studied_topics_all,
            overall_coverage_percentage=overall_cov,
            has_any_assessments=has_any_assess,
            overall_assessment_percentage=overall_assess,
            total_completed_tests=exam_analytics.total_completed_tests,
            total_weak_topics=len(weak_topic_alerts),
            continue_learning=continue_learning,
            subjects=subject_summaries,
            weak_topics=weak_topic_alerts,
            recommendations=recommendations,
            exam_analytics=exam_analytics,
            recent_activity=recent_activity,
        )

    @staticmethod
    def _build_exam_analytics(
        eval_results: List[EvaluationResult],
        attempts: List[ExamAttempt],
        test_map: Dict[int, Test],
        subject_map: Dict[int, Subject],
    ) -> ExamAnalyticsSummary:
        valid_evals = [er for er in eval_results if er.test_id in test_map]
        if not valid_evals:
            return ExamAnalyticsSummary(
                total_completed_tests=0,
                total_attempts=len(attempts),
                score_trend="insufficient_data",
            )

        percentages = [float(er.percentage) for er in valid_evals]
        avg_pct = round(sum(percentages) / len(percentages), 1)
        best_pct = round(max(percentages), 1)
        latest_pct = round(percentages[0], 1)

        trend = "insufficient_data"
        if len(percentages) >= 2:
            # eval_results sorted desc: percentages[0] is latest, percentages[1] is previous
            diff = percentages[0] - percentages[1]
            if diff >= 3.0:
                trend = "improving"
            elif diff <= -3.0:
                trend = "declining"
            else:
                trend = "stable"

        diff_buckets: Dict[str, List[float]] = {}
        subj_buckets: Dict[str, List[float]] = {}
        recent_points: List[RecentExamPoint] = []

        for er in valid_evals:
            t = test_map[er.test_id]
            s = subject_map.get(t.subject_id)
            s_name = s.name if s else "Subject"
            diff_buckets.setdefault(t.difficulty, []).append(float(er.percentage))
            subj_buckets.setdefault(s_name, []).append(float(er.percentage))
            if len(recent_points) < 10:
                recent_points.append(
                    RecentExamPoint(
                        test_id=t.id,
                        attempt_id=er.attempt_id,
                        test_title=t.title,
                        subject_id=t.subject_id,
                        subject_name=s_name,
                        difficulty=t.difficulty,
                        percentage=round(float(er.percentage), 1),
                        obtained_marks=round(float(er.obtained_marks), 1),
                        total_marks=er.total_marks,
                        evaluated_at=_as_utc(er.evaluated_at) or datetime.now(timezone.utc),
                    )
                )

        diff_avg = {k: round(sum(v) / len(v), 1) for k, v in diff_buckets.items()}
        subj_avg = {k: round(sum(v) / len(v), 1) for k, v in subj_buckets.items()}

        return ExamAnalyticsSummary(
            total_completed_tests=len(valid_evals),
            total_attempts=len(attempts),
            average_percentage=avg_pct,
            best_percentage=best_pct,
            latest_percentage=latest_pct,
            score_trend=trend,
            recent_exams=recent_points,
            difficulty_breakdown=diff_avg,
            subject_averages=subj_avg,
        )

    @staticmethod
    def _build_continue_learning(
        in_progress_attempts: List[ExamAttempt],
        in_progress_revisions: List[RevisionSession],
        recent_activity: List[ActivityTimelineItem],
        subjects: List[Subject],
        subject_map: Dict[int, Subject],
        unit_map: Dict[int, Unit],
        topic_map: Dict[int, Topic],
        test_map: Dict[int, Test],
        all_topic_items: List[TopicProgressItem],
    ) -> Optional[ContinueLearningItem]:
        if in_progress_attempts:
            att = sorted(
                in_progress_attempts,
                key=lambda a: _as_utc(a.updated_at) or datetime.min.replace(tzinfo=timezone.utc),
                reverse=True,
            )[0]
            t = test_map.get(att.test_id)
            s = subject_map.get(t.subject_id) if t else None
            if t and s:
                return ContinueLearningItem(
                    subject_id=s.id,
                    subject_name=s.name,
                    test_id=t.id,
                    attempt_id=att.id,
                    action_type="resume_test",
                    target_tab="tests",
                    label=f"Resume Exam: {t.title}",
                    reason="You have an active exam attempt waiting to be completed.",
                    timestamp=_as_utc(att.updated_at),
                )

        if in_progress_revisions:
            rev = sorted(
                in_progress_revisions,
                key=lambda r: _as_utc(r.updated_at) or datetime.min.replace(tzinfo=timezone.utc),
                reverse=True,
            )[0]
            s = subject_map.get(rev.subject_id)
            u = unit_map.get(rev.unit_id)
            top = topic_map.get(rev.topic_id)
            if s and top:
                return ContinueLearningItem(
                    subject_id=s.id,
                    subject_name=s.name,
                    unit_id=u.id if u else None,
                    unit_title=u.title if u else None,
                    topic_id=top.id,
                    topic_title=top.title,
                    action_type="resume_revision",
                    target_tab="review",
                    label=f"Continue Revision: {top.title}",
                    reason=f"Resume your targeted revision session in {s.name}.",
                    timestamp=_as_utc(rev.updated_at),
                )

        for act in recent_activity:
            if act.subject_id and act.subject_id in subject_map:
                s = subject_map[act.subject_id]
                top = topic_map.get(act.topic_id) if act.topic_id else None
                u = unit_map.get(act.unit_id) if act.unit_id else None
                tab = "learn"
                if "note" in act.activity_type:
                    tab = "notes"
                elif "test" in act.activity_type:
                    tab = "tests"
                elif "revision" in act.activity_type:
                    tab = "review"
                return ContinueLearningItem(
                    subject_id=s.id,
                    subject_name=s.name,
                    unit_id=u.id if u else None,
                    unit_title=u.title if u else None,
                    topic_id=top.id if top else None,
                    topic_title=top.title if top else None,
                    action_type="resume_recent",
                    target_tab=tab,
                    label=f"Continue {top.title if top else s.name}",
                    reason=f"Pick up where you left off ({act.title}).",
                    timestamp=act.timestamp,
                )

        unstarted = [t for t in all_topic_items if t.learning_status == TopicLearningStatus.NOT_STARTED]
        if unstarted:
            first = unstarted[0]
            s = subject_map.get(first.subject_id)
            u = unit_map.get(first.unit_id)
            if s:
                return ContinueLearningItem(
                    subject_id=s.id,
                    subject_name=s.name,
                    unit_id=u.id if u else None,
                    unit_title=u.title if u else None,
                    topic_id=first.topic_id,
                    topic_title=first.title,
                    action_type="start_next_topic",
                    target_tab="learn",
                    label=f"Start Next Topic: {first.title}",
                    reason=f"Begin studying the next topic in {s.name}.",
                )

        if subjects:
            s = subjects[0]
            return ContinueLearningItem(
                subject_id=s.id,
                subject_name=s.name,
                action_type="open_subject",
                target_tab="overview",
                label=f"Open {s.name}",
                reason="Review your syllabus or add topics to get started.",
            )
        return None

    @staticmethod
    def _build_recommendations(
        subjects: List[Subject],
        in_progress_attempts: List[ExamAttempt],
        test_map: Dict[int, Test],
        subject_map: Dict[int, Subject],
        weak_topic_alerts: List[WeakTopicAlertItem],
        all_topic_items: List[TopicProgressItem],
        unit_map: Dict[int, Unit],
    ) -> List[StudyRecommendationItem]:
        recs: List[StudyRecommendationItem] = []

        if not subjects:
            recs.append(
                StudyRecommendationItem(
                    recommendation_id="setup_first_subject",
                    priority=1,
                    category="onboarding",
                    title="Import your first course syllabus",
                    reason="Add a subject and syllabus to unlock topic-by-topic learning, notes, and mock exams.",
                    target_tab="overview",
                    cta_label="Import Syllabus",
                    estimated_minutes=5,
                )
            )
            return recs

        for att in in_progress_attempts[:1]:
            t = test_map.get(att.test_id)
            s = subject_map.get(t.subject_id) if t else None
            if t and s:
                recs.append(
                    StudyRecommendationItem(
                        recommendation_id=f"resume_attempt_{att.id}",
                        priority=1,
                        category="exam_resume",
                        title=f"Finish your in-progress exam: {t.title}",
                        reason="Complete and submit your active attempt to receive feedback and update topic mastery.",
                        subject_id=s.id,
                        subject_name=s.name,
                        test_id=t.id,
                        target_tab="tests",
                        cta_label="Resume Exam",
                        estimated_minutes=15,
                    )
                )

        for w in weak_topic_alerts[:3]:
            if w.revised_since_weak_eval:
                recs.append(
                    StudyRecommendationItem(
                        recommendation_id=f"retest_weak_{w.topic_id}",
                        priority=2,
                        category="retest_after_revision",
                        title=f"Retest {w.topic_title} after revision",
                        reason=f"You revised this topic after scoring {w.score_percentage}%. Take a focused test to verify improvement.",
                        subject_id=w.subject_id,
                        subject_name=w.subject_name,
                        unit_id=w.unit_id,
                        topic_id=w.topic_id,
                        target_tab="tests",
                        cta_label="Practice Test",
                        estimated_minutes=15,
                    )
                )
            else:
                recs.append(
                    StudyRecommendationItem(
                        recommendation_id=f"revise_weak_{w.topic_id}",
                        priority=2,
                        category="weak_topic_revision",
                        title=f"Revise weak topic: {w.topic_title}",
                        reason=f"Score is {w.score_percentage}% with {w.mistake_count} mistakes across {w.total_evaluated_questions} questions.",
                        subject_id=w.subject_id,
                        subject_name=w.subject_name,
                        unit_id=w.unit_id,
                        topic_id=w.topic_id,
                        target_tab="review",
                        cta_label="Revise Now",
                        estimated_minutes=20,
                    )
                )

        due_for_rev = [
            t for t in all_topic_items
            if t.revision_due and not any(w.topic_id == t.topic_id for w in weak_topic_alerts[:3])
        ]
        for t in due_for_rev[:2]:
            s = subject_map.get(t.subject_id)
            if s:
                recs.append(
                    StudyRecommendationItem(
                        recommendation_id=f"due_rev_{t.topic_id}",
                        priority=3,
                        category="spaced_revision",
                        title=f"Revision due: {t.title}",
                        reason=t.revision_due_reason or "Scheduled revision is due to retain mastery.",
                        subject_id=s.id,
                        subject_name=s.name,
                        unit_id=t.unit_id,
                        topic_id=t.topic_id,
                        target_tab="sheets",
                        cta_label="Review Sheet",
                        estimated_minutes=15,
                    )
                )

        if weak_topic_alerts:
            top_w = weak_topic_alerts[0]
            recs.append(
                StudyRecommendationItem(
                    recommendation_id=f"ask_assistant_weak_{top_w.topic_id}",
                    priority=3,
                    category="assistant_coaching",
                    title=f"Get guided help on {top_w.topic_title}",
                    reason=f"Ask your Academic Assistant to walk through mistakes and concepts for {top_w.topic_title} ({top_w.score_percentage}% score).",
                    subject_id=top_w.subject_id,
                    subject_name=top_w.subject_name,
                    unit_id=top_w.unit_id,
                    topic_id=top_w.topic_id,
                    target_tab="assistant",
                    cta_label="Ask Assistant",
                    estimated_minutes=10,
                )
            )

        studied_unassessed = [
            t for t in all_topic_items
            if t.learning_status in (TopicLearningStatus.EXPLICITLY_STUDIED, TopicLearningStatus.IN_PROGRESS)
            and not t.has_assessments
        ]
        for t in studied_unassessed[:2]:
            s = subject_map.get(t.subject_id)
            if s:
                recs.append(
                    StudyRecommendationItem(
                        recommendation_id=f"test_unassessed_{t.topic_id}",
                        priority=3,
                        category="practice_check",
                        title=f"Test your understanding of {t.title}",
                        reason="You have studied this topic, but it has not been assessed in an exam yet.",
                        subject_id=s.id,
                        subject_name=s.name,
                        unit_id=t.unit_id,
                        topic_id=t.topic_id,
                        target_tab="tests",
                        cta_label="Take Test",
                        estimated_minutes=15,
                    )
                )

        unstarted = [t for t in all_topic_items if t.learning_status == TopicLearningStatus.NOT_STARTED]
        for t in unstarted[:2]:
            s = subject_map.get(t.subject_id)
            u = unit_map.get(t.unit_id)
            if s:
                recs.append(
                    StudyRecommendationItem(
                        recommendation_id=f"learn_next_{t.topic_id}",
                        priority=4,
                        category="next_topic",
                        title=f"Learn {t.title}",
                        reason=f"Next unstarted topic in {s.name}" + (f" ({u.title})" if u else "") + ".",
                        subject_id=s.id,
                        subject_name=s.name,
                        unit_id=t.unit_id,
                        topic_id=t.topic_id,
                        target_tab="learn",
                        cta_label="Start Learning",
                        estimated_minutes=20,
                    )
                )

        return recs[:6]

    @staticmethod
    def get_paginated_activity(
        session: Session,
        student_id: int,
        subject_id: Optional[int] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedActivityResponse:
        subjects = session.exec(
            select(Subject).where(Subject.student_id == student_id)
        ).all()
        subject_map = {s.id: s for s in subjects}

        if subject_id is not None and subject_id not in subject_map:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this subject.")

        query = select(StudentActivity).where(StudentActivity.student_id == student_id)
        if subject_id is not None:
            query = query.where(StudentActivity.subject_id == subject_id)
        recorded = session.exec(query.order_by(StudentActivity.created_at.desc())).all()

        items: List[ActivityTimelineItem] = []
        recorded_keys = set()
        for act in recorded:
            s = subject_map.get(act.subject_id) if act.subject_id else None
            if act.entity_type and act.entity_id:
                recorded_keys.add((act.entity_type, act.entity_id))
            items.append(
                ActivityTimelineItem(
                    id=f"act_{act.id}",
                    activity_type=act.activity_type,
                    title=act.title,
                    description=act.description,
                    subject_id=act.subject_id,
                    subject_name=s.name if s else None,
                    unit_id=act.unit_id,
                    topic_id=act.topic_id,
                    entity_type=act.entity_type,
                    entity_id=act.entity_id,
                    source_origin=act.source_origin,
                    timestamp=_as_utc(act.created_at) or datetime.now(timezone.utc),
                )
            )

        # Backfill derived items for legacy pre-Phase-7.3 records without duplicates
        att_q = (
            select(ExamAttempt, Test)
            .join(Test, ExamAttempt.test_id == Test.id)
            .where(ExamAttempt.student_id == student_id, ExamAttempt.submitted_at != None)
        )
        if subject_id is not None:
            att_q = att_q.where(Test.subject_id == subject_id)
        for att, t in session.exec(att_q).all():
            if ("attempt", att.id) in recorded_keys:
                continue
            s = subject_map.get(t.subject_id)
            items.append(
                ActivityTimelineItem(
                    id=f"derived_attempt_{att.id}",
                    activity_type="test_evaluated",
                    title=f"Submitted Exam: {t.title}",
                    subject_id=t.subject_id,
                    subject_name=s.name if s else None,
                    entity_type="attempt",
                    entity_id=att.id,
                    source_origin="derived",
                    timestamp=_as_utc(att.submitted_at or att.started_at) or datetime.now(timezone.utc),
                )
            )

        items.sort(key=lambda x: x.timestamp, reverse=True)
        total = len(items)
        sliced = items[offset: offset + limit]
        return PaginatedActivityResponse(
            items=sliced,
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + limit) < total,
        )

    @staticmethod
    def get_subject_progress(
        session: Session,
        subject_id: int,
        student_id: int,
    ) -> SubjectProgressSummary:
        overview = DashboardService.get_dashboard_overview(session=session, student_id=student_id)
        for s in overview.subjects:
            if s.subject_id == subject_id:
                return s
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
