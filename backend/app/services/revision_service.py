"""Revision Service for Phase 5F.

Handles:
- Revision session creation anchored to subject, unit, and topic.
- Source tracking: topic, weak_area, mistake.
- Idempotent structured revision content generation.
- Interactive understanding checks (2-3 comprehension MCQs).
- Topic-scoped practice generation (3 questions) and isolated evaluation.
- Revision completion & history.
- Zero leakage of answer keys before submission.
- Strict multi-tenant student ownership checks.
"""

from datetime import datetime, timezone
import json
import logging
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.subject import Subject, Unit, Topic
from app.models.mistake import Mistake
from app.models.revision import (
    RevisionSession,
    RevisionSection,
    RevisionUnderstandingCheck,
    RevisionPracticeAttempt,
    RevisionPracticeQuestion,
    RevisionPracticeAnswer,
)
from app.schemas.revision import (
    RevisionSessionCreateRequest,
    RevisionSectionRead,
    UnderstandingCheckRead,
    UnderstandingCheckAnswerResponse,
    PracticeQuestionStudentRead,
    PracticeQuestionResultRead,
    PracticeAttemptRead,
    RevisionSessionRead,
    RevisionListItem,
    PracticeSubmitRequest,
)
from app.prompts.revision import (
    RevisionGenerationOutput,
    UnderstandingCheckGenerationOutput,
    RevisionPracticeGenerationOutput,
    build_revision_content_system_prompt,
    build_revision_content_user_prompt,
    build_understanding_check_system_prompt,
    build_understanding_check_user_prompt,
    build_practice_questions_system_prompt,
    build_practice_questions_user_prompt,
)
from app.prompts.evaluate_answers import (
    SHORT_ANSWER_SYSTEM_PROMPT,
    build_short_answer_eval_prompt,
)
from app.schemas.evaluation import ShortAnswerEvaluationOutput
from app.services.evaluation_service import (
    parse_numeric_with_unit,
    normalize_unit,
    is_numeric_close,
)
from app.services.weak_area_service import WeakAreaService
from app.services.llm_client import get_llm_client
from app.services.ai.types import EducationalTaskCategory

logger = logging.getLogger("studiy.revision")


class RevisionService:
    @staticmethod
    def _validate_topic_ownership(
        session: Session,
        student_id: int,
        subject_id: int,
        topic_id: int
    ) -> Tuple[Subject, Unit, Topic]:
        """Validates topic belongs to unit, unit belongs to subject, subject belongs to student."""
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

        topic = session.get(Topic, topic_id)
        if not topic:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Topic not found."
            )

        unit = session.get(Unit, topic.unit_id)
        if not unit or unit.subject_id != subject_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Topic does not belong to the specified subject."
            )

        return subject, unit, topic

    @classmethod
    def create_revision_session(
        cls,
        session: Session,
        student_id: int,
        subject_id: int,
        request: RevisionSessionCreateRequest
    ) -> RevisionSession:
        """Creates a syllabus-anchored revision session."""
        subject, unit, topic = cls._validate_topic_ownership(
            session=session,
            student_id=student_id,
            subject_id=subject_id,
            topic_id=request.topic_id
        )

        source_mistake_id = None
        if request.source_mistake_id:
            mistake = session.get(Mistake, request.source_mistake_id)
            if mistake:
                if mistake.student_id != student_id or mistake.subject_id != subject_id:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Mistake record does not belong to this student or subject."
                    )
                source_mistake_id = mistake.id

        # Determine if this topic qualifies as a weak area
        is_weak_area = False
        if request.source_type == "weak_area":
            is_weak_area = True
        else:
            try:
                weak_areas_resp = WeakAreaService.get_subject_weak_areas(
                    session=session,
                    subject_id=subject_id,
                    student_id=student_id
                )
                for t in weak_areas_resp.topics:
                    if t.topic_id == topic.id and t.is_weak_area:
                        is_weak_area = True
                        break
            except Exception as e:
                logger.warning(f"Error checking weak area status for topic {topic.id}: {e}")

        now = datetime.now(timezone.utc)
        rev_session = RevisionSession(
            student_id=student_id,
            subject_id=subject_id,
            unit_id=unit.id,
            topic_id=topic.id,
            source_type=request.source_type,
            source_mistake_id=source_mistake_id,
            source_weak_area=is_weak_area,
            status="in_progress",
            started_at=now,
            created_at=now,
            updated_at=now,
        )
        session.add(rev_session)
        session.commit()
        session.refresh(rev_session)
        return rev_session

    @classmethod
    def get_revision_session_model(
        cls,
        session: Session,
        revision_id: int,
        student_id: int
    ) -> RevisionSession:
        """Retrieves RevisionSession model ensuring strict ownership."""
        rev = session.get(RevisionSession, revision_id)
        if not rev:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Revision session not found."
            )
        if rev.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this revision session."
            )
        return rev

    @classmethod
    def get_revision_session_details(
        cls,
        session: Session,
        revision_id: int,
        student_id: int
    ) -> RevisionSessionRead:
        """Returns the full read schema for a revision session with secure practice projections."""
        rev = cls.get_revision_session_model(session, revision_id, student_id)

        subject = session.get(Subject, rev.subject_id)
        unit = session.get(Unit, rev.unit_id)
        topic = session.get(Topic, rev.topic_id)

        # Parse JSON helper lists
        def parse_str_list(raw_json: Optional[str]) -> List[str]:
            if not raw_json:
                return []
            try:
                data = json.loads(raw_json)
                return data if isinstance(data, list) else []
            except Exception:
                return []

        # Sections
        sections_stmt = select(RevisionSection).where(
            RevisionSection.revision_session_id == rev.id
        ).order_by(RevisionSection.order)
        sections = session.exec(sections_stmt).all()
        section_reads = [
            RevisionSectionRead(
                id=s.id,
                revision_session_id=s.revision_session_id,
                section_type=s.section_type,
                title=s.title,
                content=s.content,
                order=s.order,
            ) for s in sections
        ]

        # Understanding checks
        checks_stmt = select(RevisionUnderstandingCheck).where(
            RevisionUnderstandingCheck.revision_session_id == rev.id
        ).order_by(RevisionUnderstandingCheck.id)
        checks = session.exec(checks_stmt).all()
        check_reads = []
        for c in checks:
            opts = parse_str_list(c.options_json)
            is_ans = c.student_answer is not None
            check_reads.append(
                UnderstandingCheckRead(
                    id=c.id,
                    question_text=c.question_text,
                    options=opts,
                    is_answered=is_ans,
                    student_answer=c.student_answer,
                    is_correct=c.is_correct,
                    # Only reveal correct_answer and explanation once answered
                    correct_answer=c.correct_answer if is_ans else None,
                    explanation=c.explanation if is_ans else None,
                )
            )

        # Practice Attempt
        practice_attempt_stmt = select(RevisionPracticeAttempt).where(
            RevisionPracticeAttempt.revision_session_id == rev.id
        )
        practice_attempt = session.exec(practice_attempt_stmt).first()
        practice_read: Optional[PracticeAttemptRead] = None

        if practice_attempt:
            q_stmt = select(RevisionPracticeQuestion).where(
                RevisionPracticeQuestion.practice_attempt_id == practice_attempt.id
            ).order_by(RevisionPracticeQuestion.slot_index)
            questions = session.exec(q_stmt).all()

            if practice_attempt.status == "submitted":
                # Results with correct answers, explanations, and student performance
                ans_stmt = select(RevisionPracticeAnswer).where(
                    RevisionPracticeAnswer.practice_attempt_id == practice_attempt.id
                )
                answers_by_qid = {a.question_id: a for a in session.exec(ans_stmt).all()}

                results: List[PracticeQuestionResultRead] = []
                for q in questions:
                    a = answers_by_qid.get(q.id)
                    results.append(
                        PracticeQuestionResultRead(
                            id=q.id,
                            slot_index=q.slot_index,
                            question_type=q.question_type,
                            marks=q.marks,
                            question_text=q.question_text,
                            options=parse_str_list(q.options_json) if q.options_json else None,
                            student_answer=a.answer_text if a else None,
                            correct_answer=q.correct_answer,
                            explanation=q.explanation,
                            awarded_marks=a.awarded_marks if a else 0.0,
                            max_marks=q.marks,
                            outcome=a.outcome if a else "unanswered",
                            feedback=a.feedback if a else None,
                        )
                    )
                practice_read = PracticeAttemptRead(
                    id=practice_attempt.id,
                    revision_session_id=practice_attempt.revision_session_id,
                    topic_id=practice_attempt.topic_id,
                    status=practice_attempt.status,
                    total_questions=practice_attempt.total_questions,
                    total_marks=practice_attempt.total_marks,
                    obtained_marks=practice_attempt.obtained_marks,
                    percentage=practice_attempt.percentage,
                    questions=[],
                    results=results,
                )
            else:
                # In progress: NO correct answers or explanations exposed
                student_questions = [
                    PracticeQuestionStudentRead(
                        id=q.id,
                        slot_index=q.slot_index,
                        question_type=q.question_type,
                        marks=q.marks,
                        question_text=q.question_text,
                        options=parse_str_list(q.options_json) if q.options_json else None,
                    ) for q in questions
                ]
                practice_read = PracticeAttemptRead(
                    id=practice_attempt.id,
                    revision_session_id=practice_attempt.revision_session_id,
                    topic_id=practice_attempt.topic_id,
                    status=practice_attempt.status,
                    total_questions=practice_attempt.total_questions,
                    total_marks=practice_attempt.total_marks,
                    obtained_marks=None,
                    percentage=None,
                    questions=student_questions,
                    results=None,
                )

        return RevisionSessionRead(
            id=rev.id,
            student_id=rev.student_id,
            subject_id=rev.subject_id,
            unit_id=rev.unit_id,
            topic_id=rev.topic_id,
            subject_name=subject.name if subject else None,
            unit_title=unit.title if unit else None,
            topic_title=topic.title if topic else None,
            source_type=rev.source_type,
            source_mistake_id=rev.source_mistake_id,
            source_weak_area=rev.source_weak_area,
            status=rev.status,
            topic_summary=rev.topic_summary,
            focus_points=parse_str_list(rev.focus_points_json),
            mistake_patterns=parse_str_list(rev.mistake_patterns_json),
            exam_tips=parse_str_list(rev.exam_tips_json),
            sections=section_reads,
            understanding_checks=check_reads,
            practice_attempt=practice_read,
            started_at=rev.started_at,
            completed_at=rev.completed_at,
            created_at=rev.created_at,
        )

    @classmethod
    def list_subject_revisions(
        cls,
        session: Session,
        subject_id: int,
        student_id: int
    ) -> List[RevisionListItem]:
        """Lists revision sessions for a subject and student."""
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

        stmt = select(RevisionSession).where(
            RevisionSession.subject_id == subject_id,
            RevisionSession.student_id == student_id,
        ).order_by(RevisionSession.started_at.desc())
        revisions = session.exec(stmt).all()

        items = []
        for r in revisions:
            unit = session.get(Unit, r.unit_id)
            topic = session.get(Topic, r.topic_id)
            sections_count_stmt = select(RevisionSection).where(
                RevisionSection.revision_session_id == r.id
            )
            count = len(session.exec(sections_count_stmt).all())
            items.append(
                RevisionListItem(
                    id=r.id,
                    subject_id=r.subject_id,
                    unit_id=r.unit_id,
                    topic_id=r.topic_id,
                    topic_title=topic.title if topic else f"Topic #{r.topic_id}",
                    unit_title=unit.title if unit else f"Unit #{r.unit_id}",
                    source_type=r.source_type,
                    source_weak_area=r.source_weak_area,
                    status=r.status,
                    sections_count=count,
                    started_at=r.started_at,
                    completed_at=r.completed_at,
                )
            )
        return items

    @classmethod
    async def generate_revision_content(
        cls,
        session: Session,
        revision_id: int,
        student_id: int,
        regenerate: bool = False
    ) -> RevisionSessionRead:
        """Idempotently generates structured revision sections via LLM."""
        rev = cls.get_revision_session_model(session, revision_id, student_id)

        # Check existing sections for idempotency
        existing_sections_stmt = select(RevisionSection).where(
            RevisionSection.revision_session_id == rev.id
        )
        existing_sections = session.exec(existing_sections_stmt).all()

        if existing_sections and not regenerate:
            # Already generated, return existing without calling AI
            logger.info(f"Revision session {rev.id} content already exists. Returning cached content.")
            return cls.get_revision_session_details(session, revision_id, student_id)

        # Fetch syllabus anchor
        subject = session.get(Subject, rev.subject_id)
        unit = session.get(Unit, rev.unit_id)
        topic = session.get(Topic, rev.topic_id)

        if not subject or not unit or not topic:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Related syllabus entities not found for revision."
            )

        # Gather bounded student mistakes context (up to 3 recent mistakes)
        mistakes_stmt = select(Mistake).where(
            Mistake.student_id == student_id,
            Mistake.primary_topic_id == topic.id,
        ).order_by(Mistake.created_at.desc()).limit(3)
        mistake_records = session.exec(mistakes_stmt).all()

        # If source_mistake_id is explicitly set, make sure it's present
        if rev.source_mistake_id:
            explicit_m = session.get(Mistake, rev.source_mistake_id)
            if explicit_m and explicit_m not in mistake_records:
                mistake_records = [explicit_m] + list(mistake_records[:2])

        mistakes_context: List[Dict[str, any]] = []
        for m in mistake_records:
            missing = []
            if m.missing_points_json:
                try:
                    missing = json.loads(m.missing_points_json)
                except Exception:
                    pass
            mistakes_context.append({
                "question": m.explanation_snapshot or f"{m.question_type} Question",
                "student_answer": m.student_answer or "(unanswered)",
                "correct_answer": m.correct_answer_snapshot or m.reference_answer_snapshot or "",
                "feedback": m.feedback_snapshot or "",
                "missing_points": missing,
            })

        # Weak area metrics if applicable
        weak_area_metrics = None
        if rev.source_weak_area:
            try:
                wa_resp = WeakAreaService.get_subject_weak_areas(
                    session=session,
                    subject_id=subject.id,
                    student_id=student_id
                )
                for t in wa_resp.topics:
                    if t.topic_id == topic.id and t.is_weak_area:
                        weak_area_metrics = {
                            "accuracy_percentage": t.accuracy_percentage,
                            "score_percentage": t.score_percentage,
                            "marks_lost": t.total_marks_lost,
                            "mistake_count": t.mistake_count,
                            "weak_reasons": t.reasons,
                        }
                        break
            except Exception as e:
                logger.warning(f"Could not compute weak area metrics for topic {topic.id}: {e}")

        # Build prompt and call LLM
        sys_prompt = build_revision_content_system_prompt()
        weak_reasons = weak_area_metrics.get("weak_reasons") if weak_area_metrics else None
        user_prompt = build_revision_content_user_prompt(
            subject_name=subject.name,
            unit_title=unit.title,
            topic_title=topic.title,
            source_type=rev.source_type,
            weak_area_reasons=weak_reasons,
            mistakes_context=mistakes_context,
        )

        llm = get_llm_client()
        out, meta = await llm.generate_structured_with_meta(
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            response_schema=RevisionGenerationOutput,
            task=EducationalTaskCategory.TARGETED_REVISION,
            student_id=student_id,
            subject_id=rev.subject_id,
            subject_name=subject.name,
            unit_title=unit.title,
            topic_title=topic.title,
            session=session
        )

        # Clear existing sections if regenerating
        if regenerate and existing_sections:
            for es in existing_sections:
                session.delete(es)
            session.commit()

        # Update session metadata
        rev.topic_summary = out.topic_summary
        rev.focus_points_json = json.dumps(out.focus_points)
        rev.mistake_patterns_json = json.dumps(out.mistake_patterns)
        rev.exam_tips_json = json.dumps(out.exam_tips)
        rev.provenance = "mock" if getattr(meta, "provider", "") == "mock" else "ai_live"
        rev.provider = getattr(meta, "provider", None)
        rev.model = getattr(meta, "model", None)
        rev.updated_at = datetime.now(timezone.utc)
        session.add(rev)
        session.commit()

        # Persist sections
        for idx, sec in enumerate(out.sections):
            rev_sec = RevisionSection(
                revision_session_id=rev.id,
                section_type=sec.section_type,
                title=sec.title,
                content=sec.content,
                order=idx + 1,
            )
            session.add(rev_sec)
        session.commit()

        from app.services.progress_service import ProgressService
        ProgressService.on_revision_event(
            session=session,
            student_id=student_id,
            subject_id=rev.subject_id,
            unit_id=rev.unit_id,
            topic_id=rev.topic_id,
            revision_id=rev.id,
            topic_title=topic.title if topic else f"Topic #{rev.topic_id}",
            completed=False,
        )

        return cls.get_revision_session_details(session, revision_id, student_id)

    @classmethod
    async def generate_understanding_checks(
        cls,
        session: Session,
        revision_id: int,
        student_id: int
    ) -> List[UnderstandingCheckRead]:
        """Generates 2-3 comprehension check MCQs idempotently."""
        rev = cls.get_revision_session_model(session, revision_id, student_id)

        # Check existing
        existing_stmt = select(RevisionUnderstandingCheck).where(
            RevisionUnderstandingCheck.revision_session_id == rev.id
        ).order_by(RevisionUnderstandingCheck.id)
        existing = session.exec(existing_stmt).all()
        if existing:
            return cls.get_revision_session_details(session, revision_id, student_id).understanding_checks

        subject = session.get(Subject, rev.subject_id)
        subject_name = subject.name if subject else "Subject"
        topic = session.get(Topic, rev.topic_id)
        topic_title = topic.title if topic else f"Topic #{rev.topic_id}"

        focus_pts = []
        if rev.focus_points_json:
            try:
                focus_pts = json.loads(rev.focus_points_json)
            except Exception:
                pass

        sys_prompt = build_understanding_check_system_prompt()
        user_prompt = build_understanding_check_user_prompt(
            subject_name=subject_name,
            topic_title=topic_title,
            focus_points=focus_pts,
        )

        llm = get_llm_client()
        out, _meta = await llm.generate_structured_with_meta(
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            response_schema=UnderstandingCheckGenerationOutput,
            task=EducationalTaskCategory.UNDERSTANDING_CHECK_GENERATION,
            student_id=student_id,
            subject_id=rev.subject_id,
            session=session
        )

        for check_data in out.questions:
            check_record = RevisionUnderstandingCheck(
                revision_session_id=rev.id,
                question_text=check_data.question_text,
                options_json=json.dumps(check_data.options),
                correct_answer=check_data.correct_answer,
                explanation=check_data.explanation,
                student_answer=None,
                is_correct=None,
            )
            session.add(check_record)
        session.commit()

        return cls.get_revision_session_details(session, revision_id, student_id).understanding_checks

    @classmethod
    def answer_understanding_check(
        cls,
        session: Session,
        revision_id: int,
        check_id: int,
        student_answer: str,
        student_id: int
    ) -> UnderstandingCheckAnswerResponse:
        """Answers an understanding check with immediate deterministic evaluation."""
        rev = cls.get_revision_session_model(session, revision_id, student_id)

        check = session.get(RevisionUnderstandingCheck, check_id)
        if not check or check.revision_session_id != rev.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Understanding check not found for this revision session."
            )

        clean_student = student_answer.strip()
        clean_correct = (check.correct_answer or "").strip()
        is_correct = (clean_student.lower() == clean_correct.lower())

        check.student_answer = clean_student
        check.is_correct = is_correct
        check.answered_at = datetime.now(timezone.utc)
        session.add(check)
        session.commit()
        session.refresh(check)

        return UnderstandingCheckAnswerResponse(
            check_id=check.id,
            student_answer=clean_student,
            is_correct=is_correct,
            correct_answer=check.correct_answer,
            explanation=check.explanation,
        )

    @classmethod
    async def generate_practice_questions(
        cls,
        session: Session,
        revision_id: int,
        student_id: int
    ) -> PracticeAttemptRead:
        """Generates 3 topic-scoped practice questions idempotently."""
        rev = cls.get_revision_session_model(session, revision_id, student_id)

        # Check existing attempt
        existing_attempt_stmt = select(RevisionPracticeAttempt).where(
            RevisionPracticeAttempt.revision_session_id == rev.id
        )
        existing_attempt = session.exec(existing_attempt_stmt).first()
        if existing_attempt:
            return cls.get_revision_session_details(session, revision_id, student_id).practice_attempt

        subject = session.get(Subject, rev.subject_id)
        subject_name = subject.name if subject else "Subject"
        unit = session.get(Unit, rev.unit_id)
        unit_title = unit.title if unit else f"Unit #{rev.unit_id}"
        topic = session.get(Topic, rev.topic_id)
        topic_title = topic.title if topic else f"Topic #{rev.topic_id}"

        focus_pts = []
        if rev.focus_points_json:
            try:
                focus_pts = json.loads(rev.focus_points_json)
            except Exception:
                pass

        sys_prompt = build_practice_questions_system_prompt()
        user_prompt = build_practice_questions_user_prompt(
            subject_name=subject_name,
            unit_title=unit_title,
            topic_title=topic_title,
            focus_points=focus_pts,
        )

        llm = get_llm_client()
        out, _meta = await llm.generate_structured_with_meta(
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            response_schema=RevisionPracticeGenerationOutput,
            task=EducationalTaskCategory.QUESTION_GENERATION,
            student_id=student_id,
            subject_id=rev.subject_id,
            session=session
        )

        total_marks = sum(q.marks for q in out.questions)
        attempt = RevisionPracticeAttempt(
            revision_session_id=rev.id,
            student_id=student_id,
            topic_id=rev.topic_id,
            status="in_progress",
            total_questions=len(out.questions),
            total_marks=total_marks,
            obtained_marks=0.0,
            percentage=0.0,
            started_at=datetime.now(timezone.utc),
        )
        session.add(attempt)
        session.commit()
        session.refresh(attempt)

        for idx, q_data in enumerate(out.questions):
            opts_json = json.dumps(q_data.options) if q_data.options else None
            rubric_json = json.dumps(q_data.rubric) if q_data.rubric else None
            num_json = json.dumps(q_data.numerical_data) if q_data.numerical_data else None

            q_record = RevisionPracticeQuestion(
                practice_attempt_id=attempt.id,
                slot_index=idx + 1,
                question_type=q_data.question_type,
                marks=q_data.marks,
                question_text=q_data.question_text,
                options_json=opts_json,
                correct_answer=q_data.correct_answer,
                explanation=q_data.explanation,
                rubric_json=rubric_json,
                numerical_data_json=num_json,
            )
            session.add(q_record)
        session.commit()

        return cls.get_revision_session_details(session, revision_id, student_id).practice_attempt

    @classmethod
    async def submit_practice(
        cls,
        session: Session,
        revision_id: int,
        student_id: int,
        request: PracticeSubmitRequest
    ) -> PracticeAttemptRead:
        """Submits practice answers, evaluates deterministically/semantically, and returns results."""
        rev = cls.get_revision_session_model(session, revision_id, student_id)

        attempt_stmt = select(RevisionPracticeAttempt).where(
            RevisionPracticeAttempt.revision_session_id == rev.id
        )
        attempt = session.exec(attempt_stmt).first()
        if not attempt:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Practice attempt not found for this revision session."
            )
        if attempt.student_id != student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have access to this practice attempt."
            )

        if attempt.status == "submitted":
            # Already submitted, return existing result
            return cls.get_revision_session_details(session, revision_id, student_id).practice_attempt

        q_stmt = select(RevisionPracticeQuestion).where(
            RevisionPracticeQuestion.practice_attempt_id == attempt.id
        ).order_by(RevisionPracticeQuestion.slot_index)
        questions = session.exec(q_stmt).all()

        total_obtained = 0.0

        for q in questions:
            # Answer key might be int or str in JSON dictionary
            student_ans = request.answers.get(str(q.id)) or request.answers.get(q.id) or ""
            student_ans_clean = student_ans.strip() if student_ans else ""

            awarded = 0.0
            outcome = "unanswered"
            feedback = None

            if not student_ans_clean:
                outcome = "unanswered"
                awarded = 0.0
                feedback = "Question was not answered."
            elif q.question_type == "mcq":
                # Deterministic MCQ
                if student_ans_clean.lower() == (q.correct_answer or "").strip().lower():
                    awarded = float(q.marks)
                    outcome = "correct"
                    feedback = q.explanation or "Correct answer selected."
                else:
                    awarded = 0.0
                    outcome = "incorrect"
                    feedback = q.explanation or f"Incorrect. Correct answer is: {q.correct_answer}"
            elif q.question_type == "numerical":
                # Deterministic Numerical
                student_val, student_unit = parse_numeric_with_unit(student_ans_clean)
                expected_val, exp_unit_from_ans = parse_numeric_with_unit(q.correct_answer)
                exp_unit = None
                if q.numerical_data_json:
                    try:
                        nd = json.loads(q.numerical_data_json)
                        exp_unit = nd.get("units")
                    except Exception:
                        pass
                if not exp_unit:
                    exp_unit = exp_unit_from_ans
                exp_unit = normalize_unit(exp_unit)

                if student_val is None or expected_val is None:
                    awarded = 0.0
                    outcome = "incorrect"
                    feedback = "Could not parse numerical value."
                elif exp_unit and student_unit and student_unit != exp_unit:
                    awarded = 0.0
                    outcome = "incorrect"
                    feedback = f"Unit mismatch: expected '{exp_unit}', received '{student_unit}'."
                elif is_numeric_close(student_val, expected_val, abs_tol=0.05, rel_tol=0.02):
                    awarded = float(q.marks)
                    outcome = "correct"
                    feedback = q.explanation or f"Correct numerical answer ({student_val})."
                else:
                    awarded = 0.0
                    outcome = "incorrect"
                    feedback = f"Incorrect value: {student_val}. Expected: {expected_val}."
            elif q.question_type == "short_answer":
                # Semantic short answer evaluation via LLM
                rubric_points = []
                if q.rubric_json:
                    try:
                        rubric_points = json.loads(q.rubric_json)
                    except Exception:
                        rubric_points = []

                prompt_user = build_short_answer_eval_prompt(
                    question_text=q.question_text,
                    max_marks=q.marks,
                    reference_answer=q.correct_answer,
                    key_points=rubric_points,
                    student_answer=student_ans_clean,
                )
                try:
                    llm = get_llm_client()
                    eval_out, _meta = await llm.generate_structured_with_meta(
                        system_prompt=SHORT_ANSWER_SYSTEM_PROMPT,
                        user_prompt=prompt_user,
                        response_schema=ShortAnswerEvaluationOutput,
                        task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                        student_id=student_id,
                        subject_id=rev.subject_id,
                        session=session
                    )
                    awarded = min(max(float(eval_out.awarded_marks), 0.0), float(q.marks))
                    outcome = "correct" if awarded >= q.marks * 0.85 else ("partial" if awarded > 0 else "incorrect")
                    feedback = eval_out.feedback
                except Exception as e:
                    logger.warning(f"Error evaluating revision short answer {q.id}: {e}")
                    # Safe fallback
                    awarded = 0.0
                    outcome = "incorrect"
                    feedback = "Evaluation completed with default scoring."
            else:
                # Default fallback
                if student_ans_clean.lower() == (q.correct_answer or "").strip().lower():
                    awarded = float(q.marks)
                    outcome = "correct"
                else:
                    awarded = 0.0
                    outcome = "incorrect"
                feedback = q.explanation

            total_obtained += awarded

            ans_rec = RevisionPracticeAnswer(
                practice_attempt_id=attempt.id,
                question_id=q.id,
                answer_text=student_ans_clean,
                awarded_marks=round(awarded, 2),
                max_marks=q.marks,
                outcome=outcome,
                feedback=feedback,
            )
            session.add(ans_rec)

        attempt.obtained_marks = round(total_obtained, 2)
        pct = (total_obtained / attempt.total_marks * 100.0) if attempt.total_marks > 0 else 0.0
        attempt.percentage = round(pct, 2)
        attempt.status = "submitted"
        attempt.completed_at = datetime.now(timezone.utc)
        session.add(attempt)
        session.commit()

        return cls.get_revision_session_details(session, revision_id, student_id).practice_attempt

    @classmethod
    def complete_revision(
        cls,
        session: Session,
        revision_id: int,
        student_id: int
    ) -> RevisionSessionRead:
        """Marks a revision session as completed."""
        rev = cls.get_revision_session_model(session, revision_id, student_id)
        rev.status = "completed"
        rev.completed_at = datetime.now(timezone.utc)
        rev.updated_at = datetime.now(timezone.utc)
        session.add(rev)
        session.commit()

        from app.services.progress_service import ProgressService
        topic = session.get(Topic, rev.topic_id)
        ProgressService.on_revision_event(
            session=session,
            student_id=student_id,
            subject_id=rev.subject_id,
            unit_id=rev.unit_id,
            topic_id=rev.topic_id,
            revision_id=rev.id,
            topic_title=topic.title if topic else f"Topic #{rev.topic_id}",
            completed=True,
        )

        return cls.get_revision_session_details(session, revision_id, student_id)
