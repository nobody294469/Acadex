"""Deterministic PYQ Analytics & Personalized Preparation Recommendations (Phase 9).

Zero AI/LLM calls. Uses only confirmed papers/questions for historical statistics,
avoids double-counting marks on multi-topic questions, and never presents historical
frequency as a future examination probability prediction.
"""

from typing import Dict, List, Optional
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.progress import TopicProgress
from app.models.pyq import PYQPaper, PYQQuestion, PYQTopicMapping
from app.models.subject import Subject, Topic, Unit
from app.schemas.pyq import (
    PYQAnalyticsResponse,
    PYQRecommendationItem,
    RepeatedQuestionGroup,
    TopicFrequencyItem,
    UnitFrequencyItem,
)
from app.services.weak_area_service import WeakAreaService


class PYQAnalyticsService:
    @staticmethod
    def get_subject_analytics(
        session: Session,
        subject_id: int,
        student_id: int,
    ) -> PYQAnalyticsResponse:
        subject = session.get(Subject, subject_id)
        if not subject:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
        if subject.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this subject.")

        papers = session.exec(
            select(PYQPaper).where(PYQPaper.subject_id == subject_id, PYQPaper.student_id == student_id)
        ).all()
        confirmed_papers = [
            p
            for p in papers
            if p.review_status == "confirmed"
            and getattr(p, "resource_type", "previous_year_paper") == "previous_year_paper"
        ]
        confirmed_non_pyq_papers = [
            p
            for p in papers
            if p.review_status == "confirmed"
            and getattr(p, "resource_type", "previous_year_paper") != "previous_year_paper"
        ]
        unconfirmed_count = sum(1 for p in papers if p.review_status != "confirmed")
        confirmed_paper_map = {p.id: p for p in confirmed_papers}
        confirmed_paper_ids = list(confirmed_paper_map.keys())

        units = session.exec(select(Unit).where(Unit.subject_id == subject_id).order_by(Unit.order)).all()
        unit_map = {u.id: u for u in units}
        unit_ids = list(unit_map.keys())

        # Compute non-PYQ descriptive statistics (strictly isolated from historical PYQ frequencies)
        non_pyq_by_type: Dict[str, int] = {}
        for np_p in confirmed_non_pyq_papers:
            rt = getattr(np_p, "resource_type", "other_practice")
            non_pyq_by_type[rt] = non_pyq_by_type.get(rt, 0) + 1
        non_pyq_ids = [p.id for p in confirmed_non_pyq_papers if p.id is not None]
        non_pyq_questions = (
            session.exec(
                select(PYQQuestion).where(
                    PYQQuestion.paper_id.in_(non_pyq_ids),
                    PYQQuestion.student_id == student_id,
                    PYQQuestion.student_confirmed == True,
                )
            ).all()
            if non_pyq_ids
            else []
        )
        non_pyq_numerical_count = sum(1 for nq in non_pyq_questions if nq.question_type == "numerical")
        non_pyq_unit_coverage: Dict[str, int] = {}
        if non_pyq_questions:
            nq_ids = [nq.id for nq in non_pyq_questions if nq.id is not None]
            nq_maps = session.exec(
                select(PYQTopicMapping).where(
                    PYQTopicMapping.pyq_question_id.in_(nq_ids),
                    PYQTopicMapping.is_primary == True,
                )
            ).all()
            for mp in nq_maps:
                if mp.unit_id and mp.unit_id in unit_map:
                    u_title = unit_map[mp.unit_id].title
                    non_pyq_unit_coverage[u_title] = non_pyq_unit_coverage.get(u_title, 0) + 1

        if not confirmed_paper_ids:
            return PYQAnalyticsResponse(
                subject_id=subject_id,
                confirmed_papers_count=0,
                unconfirmed_papers_count=unconfirmed_count,
                confirmed_questions_count=0,
                compulsory_questions_count=0,
                optional_questions_count=0,
                out_of_syllabus_count=0,
                unmapped_count=0,
                total_offered_marks_known=0.0,
                total_attainable_marks_known=0.0,
                unknown_marks_questions_count=0,
                non_pyq_resources_count=len(confirmed_non_pyq_papers),
                non_pyq_questions_count=len(non_pyq_questions),
                non_pyq_numerical_count=non_pyq_numerical_count,
                non_pyq_by_type=non_pyq_by_type,
                non_pyq_unit_coverage=non_pyq_unit_coverage,
            )

        topics = (
            session.exec(select(Topic).where(Topic.unit_id.in_(unit_ids)).order_by(Topic.order)).all()
            if unit_ids
            else []
        )
        topic_map = {t.id: t for t in topics}

        questions = session.exec(
            select(PYQQuestion).where(
                PYQQuestion.paper_id.in_(confirmed_paper_ids),
                PYQQuestion.student_id == student_id,
                PYQQuestion.student_confirmed == True,
            )
        ).all()
        q_ids = [q.id for q in questions]
        mappings = (
            session.exec(select(PYQTopicMapping).where(PYQTopicMapping.pyq_question_id.in_(q_ids))).all()
            if q_ids
            else []
        )
        maps_by_q: Dict[int, List[PYQTopicMapping]] = {}
        for m in mappings:
            maps_by_q.setdefault(m.pyq_question_id, []).append(m)

        comp_cnt = 0
        opt_cnt = 0
        oos_cnt = 0
        unmapped_cnt = 0
        unknown_marks_cnt = 0
        offered_marks_sum = 0.0
        q_type_dist: Dict[str, int] = {}
        marks_dist: Dict[str, int] = {}
        year_q_counts: Dict[str, int] = {}
        fp_groups: Dict[str, List[PYQQuestion]] = {}

        # Topic & unit aggregation (distinct papers + occurrence count + primary-topic marks to avoid double counting)
        topic_occ: Dict[int, int] = {}
        topic_papers: Dict[int, set[int]] = {}
        topic_marks: Dict[int, float] = {}
        unit_occ: Dict[int, int] = {}
        unit_papers: Dict[int, set[int]] = {}
        unit_marks: Dict[int, float] = {}

        for q in questions:
            if q.is_compulsory:
                comp_cnt += 1
            else:
                opt_cnt += 1
            if q.is_out_of_syllabus or q.mapping_status == "out_of_syllabus":
                oos_cnt += 1
            if q.mapping_status == "unmapped":
                unmapped_cnt += 1
            if q.marks is None:
                unknown_marks_cnt += 1
            else:
                offered_marks_sum += float(q.marks)
                m_key = f"{int(q.marks) if float(q.marks).is_integer() else q.marks}m"
                marks_dist[m_key] = marks_dist.get(m_key, 0) + 1

            q_type_dist[q.question_type] = q_type_dist.get(q.question_type, 0) + 1
            paper = confirmed_paper_map.get(q.paper_id)
            y_key = str(paper.exam_year) if (paper and paper.exam_year) else "Unknown Year"
            year_q_counts[y_key] = year_q_counts.get(y_key, 0) + 1
            fp_groups.setdefault(q.text_fingerprint, []).append(q)

            q_maps = maps_by_q.get(q.id, [])
            seen_topics_for_q = set()
            seen_units_for_q = set()
            for m in q_maps:
                if m.topic_id and m.topic_id in topic_map and m.topic_id not in seen_topics_for_q:
                    seen_topics_for_q.add(m.topic_id)
                    topic_occ[m.topic_id] = topic_occ.get(m.topic_id, 0) + 1
                    topic_papers.setdefault(m.topic_id, set()).add(q.paper_id)
                    if m.is_primary and q.marks is not None:
                        topic_marks[m.topic_id] = topic_marks.get(m.topic_id, 0.0) + float(q.marks)

                u_id = m.unit_id or (topic_map[m.topic_id].unit_id if (m.topic_id and m.topic_id in topic_map) else None)
                if u_id and u_id in unit_map and u_id not in seen_units_for_q:
                    seen_units_for_q.add(u_id)
                    unit_occ[u_id] = unit_occ.get(u_id, 0) + 1
                    unit_papers.setdefault(u_id, set()).add(q.paper_id)
                    if m.is_primary and q.marks is not None:
                        unit_marks[u_id] = unit_marks.get(u_id, 0.0) + float(q.marks)

        total_conf_papers = len(confirmed_papers)
        attainable_sum = sum(float(p.max_attainable_marks) for p in confirmed_papers if p.max_attainable_marks is not None)

        topic_freqs: List[TopicFrequencyItem] = []
        for tid, occ in topic_occ.items():
            top = topic_map[tid]
            unit = unit_map.get(top.unit_id)
            distinct_cnt = len(topic_papers.get(tid, set()))
            freq_pct = round((distinct_cnt / total_conf_papers) * 100.0, 1) if total_conf_papers > 0 else 0.0
            topic_freqs.append(
                TopicFrequencyItem(
                    topic_id=tid,
                    topic_title=top.title,
                    unit_id=top.unit_id,
                    unit_title=unit.title if unit else "",
                    occurrence_count=occ,
                    distinct_paper_count=distinct_cnt,
                    total_confirmed_papers=total_conf_papers,
                    historical_paper_frequency_pct=freq_pct,
                    attributed_marks=round(topic_marks.get(tid, 0.0), 1),
                )
            )
        topic_freqs.sort(key=lambda x: (x.distinct_paper_count, x.occurrence_count), reverse=True)

        unit_freqs: List[UnitFrequencyItem] = []
        for uid, occ in unit_occ.items():
            u = unit_map[uid]
            unit_freqs.append(
                UnitFrequencyItem(
                    unit_id=uid,
                    unit_title=u.title,
                    occurrence_count=occ,
                    distinct_paper_count=len(unit_papers.get(uid, set())),
                    attributed_marks=round(unit_marks.get(uid, 0.0), 1),
                )
            )
        unit_freqs.sort(key=lambda x: x.occurrence_count, reverse=True)

        repeated: List[RepeatedQuestionGroup] = []
        for fp, grp in fp_groups.items():
            if len(grp) > 1:
                p_ids = sorted({g.paper_id for g in grp})
                years = [confirmed_paper_map[pid].exam_year for pid in p_ids if pid in confirmed_paper_map]
                repeated.append(
                    RepeatedQuestionGroup(
                        fingerprint=fp,
                        representative_text=grp[0].original_text[:220],
                        occurrence_count=len(grp),
                        paper_ids=p_ids,
                        exam_years=years,
                    )
                )
        repeated.sort(key=lambda r: r.occurrence_count, reverse=True)

        return PYQAnalyticsResponse(
            subject_id=subject_id,
            confirmed_papers_count=total_conf_papers,
            unconfirmed_papers_count=unconfirmed_count,
            confirmed_questions_count=len(questions),
            compulsory_questions_count=comp_cnt,
            optional_questions_count=opt_cnt,
            out_of_syllabus_count=oos_cnt,
            unmapped_count=unmapped_cnt,
            total_offered_marks_known=round(offered_marks_sum, 1),
            total_attainable_marks_known=round(attainable_sum, 1),
            unknown_marks_questions_count=unknown_marks_cnt,
            question_type_distribution=q_type_dist,
            marks_distribution=marks_dist,
            year_question_counts=year_q_counts,
            topic_frequencies=topic_freqs,
            unit_frequencies=unit_freqs,
            repeated_questions=repeated,
            non_pyq_resources_count=len(confirmed_non_pyq_papers),
            non_pyq_questions_count=len(non_pyq_questions),
            non_pyq_numerical_count=non_pyq_numerical_count,
            non_pyq_by_type=non_pyq_by_type,
            non_pyq_unit_coverage=non_pyq_unit_coverage,
        )

    @staticmethod
    def get_personalized_recommendations(
        session: Session,
        subject_id: int,
        student_id: int,
    ) -> List[PYQRecommendationItem]:
        analytics = PYQAnalyticsService.get_subject_analytics(session, subject_id, student_id)
        wa = WeakAreaService.get_subject_weak_areas(session, subject_id, student_id)
        wa_map = {t.topic_id: t for t in wa.topics}

        tp_rows = session.exec(
            select(TopicProgress).where(TopicProgress.student_id == student_id, TopicProgress.subject_id == subject_id)
        ).all()
        tp_map = {tp.topic_id: tp for tp in tp_rows}

        recs: List[PYQRecommendationItem] = []
        seen_topics = set()

        for tf in analytics.topic_frequencies:
            seen_topics.add(tf.topic_id)
            w_info = wa_map.get(tf.topic_id)
            tp = tp_map.get(tf.topic_id)
            has_assess = bool(w_info and not w_info.insufficient_evidence)
            score = w_info.score_percentage if (w_info and w_info.total_questions_evaluated > 0) else None

            if w_info and w_info.is_weak_area:
                recs.append(
                    PYQRecommendationItem(
                        topic_id=tf.topic_id,
                        topic_title=tf.topic_title,
                        unit_title=tf.unit_title,
                        historical_paper_count=tf.distinct_paper_count,
                        total_confirmed_papers=tf.total_confirmed_papers,
                        historical_frequency_pct=tf.historical_paper_frequency_pct,
                        student_assessment_score=score,
                        student_has_assessments=has_assess,
                        category="frequent_and_weak",
                        reason=(
                            f"{tf.topic_title} appeared in {tf.distinct_paper_count} of {tf.total_confirmed_papers} "
                            f"confirmed papers ({tf.historical_paper_frequency_pct}% historical frequency), "
                            f"and your assessment score is {score}%."
                        ),
                        recommended_action="Revise weak topic and practice historical PYQs",
                    )
                )
            elif not tp or tp.learning_status == "not_started":
                recs.append(
                    PYQRecommendationItem(
                        topic_id=tf.topic_id,
                        topic_title=tf.topic_title,
                        unit_title=tf.unit_title,
                        historical_paper_count=tf.distinct_paper_count,
                        total_confirmed_papers=tf.total_confirmed_papers,
                        historical_frequency_pct=tf.historical_paper_frequency_pct,
                        student_assessment_score=score,
                        student_has_assessments=has_assess,
                        category="frequent_unstudied",
                        reason=(
                            f"{tf.topic_title} appeared in {tf.distinct_paper_count} of {tf.total_confirmed_papers} "
                            f"confirmed papers and has not been studied yet."
                        ),
                        recommended_action="Learn topic and review past paper questions",
                    )
                )
            elif not has_assess:
                recs.append(
                    PYQRecommendationItem(
                        topic_id=tf.topic_id,
                        topic_title=tf.topic_title,
                        unit_title=tf.unit_title,
                        historical_paper_count=tf.distinct_paper_count,
                        total_confirmed_papers=tf.total_confirmed_papers,
                        historical_frequency_pct=tf.historical_paper_frequency_pct,
                        student_assessment_score=None,
                        student_has_assessments=False,
                        category="insufficient_assessment_evidence",
                        reason=(
                            f"{tf.topic_title} appeared in {tf.distinct_paper_count} of {tf.total_confirmed_papers} "
                            f"confirmed papers, but you have insufficient assessment evidence."
                        ),
                        recommended_action="Practice historical PYQs on this topic",
                    )
                )

        # Do not ignore syllabus topics that have not yet appeared in uploaded papers
        for tid, w_info in wa_map.items():
            if tid in seen_topics:
                continue
            tp = tp_map.get(tid)
            if w_info.is_weak_area or not tp or tp.learning_status == "not_started":
                recs.append(
                    PYQRecommendationItem(
                        topic_id=tid,
                        topic_title=w_info.topic_title,
                        unit_title=w_info.unit_title,
                        historical_paper_count=0,
                        total_confirmed_papers=analytics.confirmed_papers_count,
                        historical_frequency_pct=0.0,
                        student_assessment_score=w_info.score_percentage if w_info.total_questions_evaluated > 0 else None,
                        student_has_assessments=not w_info.insufficient_evidence,
                        category="syllabus_coverage_gap",
                        reason=(
                            f"{w_info.topic_title} is part of your confirmed syllabus"
                            + (" and is currently flagged weak." if w_info.is_weak_area else " and has not been studied yet.")
                        ),
                        recommended_action="Study syllabus topic to avoid blind spots",
                    )
                )

        return recs[:8]
