import json
from datetime import datetime, timezone
from typing import Optional, List, Tuple
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.learning import LearningSession, LearningMessage, UnderstandingCheck
from app.schemas.learn import (
    TopicExplanationRequest,
    TopicExplanationResponse,
    FollowUpRequest,
    FollowUpResponse,
    LearningSessionDetailRead,
    LearningMessageRead,
    UnderstandingCheckGenerationResponse,
    UnderstandingCheckQuestionRead,
    UnderstandingCheckAnswerRequest
)
from app.services.llm_client import get_llm_client
from app.services.ai.types import EducationalTaskCategory
from app.prompts.explain_topic import (
    EXPLAIN_TOPIC_SYSTEM_PROMPT,
    FOLLOW_UP_SYSTEM_PROMPT,
    build_explain_topic_prompt,
    build_follow_up_prompt
)
from app.prompts.test_understanding import (
    TEST_UNDERSTANDING_SYSTEM_PROMPT,
    build_test_understanding_prompt
)


class LearningService:
    @staticmethod
    def verify_topic_access(session: Session, topic_id: int, student_id: int) -> Tuple[Topic, Unit, Subject]:
        """Verifies that the requested topic belongs to a unit and subject owned by the authenticated student."""
        topic = session.get(Topic, topic_id)
        if not topic:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")

        unit = session.get(Unit, topic.unit_id)
        if not unit:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unit not found for topic")

        subject = session.get(Subject, unit.subject_id)
        if not subject or subject.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this topic")

        return topic, unit, subject

    @classmethod
    def get_or_create_session(
        cls,
        session: Session,
        topic_id: int,
        student_id: int,
        mode: Optional[str] = None
    ) -> LearningSession:
        """Retrieves existing active learning session or creates a new one for the student/topic/mode."""
        query = select(LearningSession).where(
            LearningSession.topic_id == topic_id,
            LearningSession.student_id == student_id
        )
        if mode:
            query = query.where(LearningSession.mode == mode)
        statement = query.order_by(LearningSession.created_at.desc())
        learn_session = session.exec(statement).first()

        if not learn_session:
            learn_session = LearningSession(
                student_id=student_id,
                topic_id=topic_id,
                mode=mode or "simple",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc)
            )
            session.add(learn_session)
            session.commit()
            session.refresh(learn_session)

        return learn_session

    @classmethod
    async def explain_topic(
        cls,
        session: Session,
        topic_id: int,
        student: Student,
        request: TopicExplanationRequest
    ) -> LearningSessionDetailRead:
        topic, unit, subject = cls.verify_topic_access(session, topic_id, student.id)
        learn_session = cls.get_or_create_session(session, topic_id, student.id, mode=request.mode)

        # Check if an explanation already exists for this mode and can be retrieved directly
        should_generate = False
        if not learn_session.explanation:
            should_generate = True
        elif request.differently:
            should_generate = True
        elif request.mode == "custom" and request.custom_instruction:
            # Custom instructions explicitly request custom tailoring
            should_generate = True

        if not should_generate:
            return cls._build_session_detail_response(learn_session, topic, unit, subject)

        # Retrieve previous explanation overview if asking to explain differently
        prev_overview = ""
        if request.differently and learn_session.explanation:
            try:
                prev_data = json.loads(learn_session.explanation)
                prev_overview = prev_data.get("overview", "")
            except Exception:
                prev_overview = ""

        # Generate structured explanation
        llm = get_llm_client()
        prompt = build_explain_topic_prompt(
            subject_name=subject.name,
            unit_title=unit.title,
            topic_title=topic.title,
            mode=request.mode,
            differently=request.differently,
            previous_overview=prev_overview,
            custom_instruction=request.custom_instruction
        )

        if request.differently:
            task = EducationalTaskCategory.ALTERNATIVE_EXPLANATION
        elif request.mode == "detailed":
            task = EducationalTaskCategory.DETAILED_EXPLANATION
        else:
            task = EducationalTaskCategory.SIMPLE_EXPLANATION

        explanation_response, meta = await llm.generate_structured_with_meta(
            system_prompt=EXPLAIN_TOPIC_SYSTEM_PROMPT,
            user_prompt=prompt,
            response_schema=TopicExplanationResponse,
            task=task,
            student_id=student.id,
            subject_id=subject.id,
            subject_name=subject.name,
            unit_title=unit.title,
            topic_title=topic.title,
            session=session
        )

        # Update and persist session
        learn_session.mode = request.mode
        learn_session.explanation = explanation_response.model_dump_json()
        prov = "mock" if getattr(meta, "provider", "") == "mock" else "ai_live"
        learn_session.provenance = prov
        learn_session.provider = getattr(meta, "provider", None)
        learn_session.model = getattr(meta, "model", None)
        learn_session.updated_at = datetime.now(timezone.utc)
        session.add(learn_session)
        session.commit()
        session.refresh(learn_session)

        from app.services.progress_service import ProgressService
        ProgressService.on_learning_session_created(
            session=session,
            student_id=student.id,
            subject_id=subject.id,
            unit_id=unit.id,
            topic_id=topic.id,
            session_id=learn_session.id,
            topic_title=topic.title,
            mode=learn_session.mode,
        )

        return cls._build_session_detail_response(learn_session, topic, unit, subject)

    @classmethod
    async def ask_follow_up(
        cls,
        session: Session,
        topic_id: int,
        student: Student,
        request: FollowUpRequest
    ) -> LearningMessageRead:
        topic, unit, subject = cls.verify_topic_access(session, topic_id, student.id)
        learn_session = cls.get_or_create_session(session, topic_id, student.id)

        # Extract base explanation summary
        overview = ""
        if learn_session.explanation:
            try:
                data = json.loads(learn_session.explanation)
                overview = data.get("overview", "")
            except Exception:
                overview = ""

        # Query recent message history
        messages_stmt = select(LearningMessage).where(
            LearningMessage.session_id == learn_session.id
        ).order_by(LearningMessage.created_at.asc())
        history_msgs = session.exec(messages_stmt).all()
        history_dicts = [{"role": m.role, "content": m.content} for m in history_msgs]

        # Record student user message in database
        user_msg = LearningMessage(
            session_id=learn_session.id,
            role="user",
            content=request.question,
            created_at=datetime.now(timezone.utc)
        )
        session.add(user_msg)
        session.commit()

        # Build prompt & query LLM
        sys_prompt = FOLLOW_UP_SYSTEM_PROMPT.format(
            topic_title=topic.title,
            unit_title=unit.title,
            subject_name=subject.name
        )
        prompt = build_follow_up_prompt(
            subject_name=subject.name,
            unit_title=unit.title,
            topic_title=topic.title,
            explanation_summary=overview,
            recent_messages=history_dicts,
            student_question=request.question
        )

        llm = get_llm_client()
        followup_res, meta = await llm.generate_structured_with_meta(
            system_prompt=sys_prompt,
            user_prompt=prompt,
            response_schema=FollowUpResponse,
            task=EducationalTaskCategory.FOLLOW_UP_LEARNING,
            student_id=student.id,
            subject_id=subject.id,
            session=session
        )

        # Record assistant reply message in database
        assistant_msg = LearningMessage(
            session_id=learn_session.id,
            role="assistant",
            content=followup_res.answer,
            created_at=datetime.now(timezone.utc)
        )
        session.add(assistant_msg)
        learn_session.updated_at = datetime.now(timezone.utc)
        session.add(learn_session)
        session.commit()
        session.refresh(assistant_msg)

        return LearningMessageRead.model_validate(assistant_msg)

    @classmethod
    async def generate_understanding_check(
        cls,
        session: Session,
        topic_id: int,
        student: Student
    ) -> List[UnderstandingCheckQuestionRead]:
        topic, unit, subject = cls.verify_topic_access(session, topic_id, student.id)
        learn_session = cls.get_or_create_session(session, topic_id, student.id)

        overview = ""
        if learn_session.explanation:
            try:
                data = json.loads(learn_session.explanation)
                overview = data.get("overview", "")
            except Exception:
                pass

        prompt = build_test_understanding_prompt(
            subject_name=subject.name,
            unit_title=unit.title,
            topic_title=topic.title,
            explanation_summary=overview
        )

        llm = get_llm_client()
        res, meta = await llm.generate_structured_with_meta(
            system_prompt=TEST_UNDERSTANDING_SYSTEM_PROMPT,
            user_prompt=prompt,
            response_schema=UnderstandingCheckGenerationResponse,
            task=EducationalTaskCategory.UNDERSTANDING_CHECK_GENERATION,
            student_id=student.id,
            subject_id=subject.id,
            session=session
        )

        created_checks = []
        for q in res.questions:
            check = UnderstandingCheck(
                session_id=learn_session.id,
                student_id=student.id,
                topic_id=topic.id,
                question=q.question,
                options_json=json.dumps(q.options),
                correct_answer=q.correct_answer,
                feedback=q.feedback,
                created_at=datetime.now(timezone.utc)
            )
            session.add(check)
            created_checks.append(check)

        session.commit()
        for c in created_checks:
            session.refresh(c)

        return [cls._format_check_read(c) for c in created_checks]

    @classmethod
    def answer_understanding_check(
        cls,
        session: Session,
        topic_id: int,
        check_id: int,
        student: Student,
        request: UnderstandingCheckAnswerRequest
    ) -> UnderstandingCheckQuestionRead:
        topic, unit, subject = cls.verify_topic_access(session, topic_id, student.id)
        check = session.get(UnderstandingCheck, check_id)
        if not check or check.student_id != student.id or check.topic_id != topic.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Understanding check not found")

        # Evaluate correctness
        is_correct = (request.selected_answer.strip().lower() == check.correct_answer.strip().lower())
        check.student_answer = request.selected_answer
        check.is_correct = is_correct
        check.answered_at = datetime.now(timezone.utc)

        session.add(check)
        session.commit()
        session.refresh(check)

        from app.services.progress_service import ProgressService
        ProgressService.on_understanding_check_answered(
            session=session,
            student_id=student.id,
            subject_id=subject.id,
            unit_id=unit.id,
            topic_id=topic.id,
            check_id=check.id,
            is_correct=is_correct,
            topic_title=topic.title,
        )

        return cls._format_check_read(check)

    @classmethod
    def get_session_detail(
        cls,
        session: Session,
        topic_id: int,
        student_id: int,
        mode: Optional[str] = None
    ) -> LearningSessionDetailRead:
        topic, unit, subject = cls.verify_topic_access(session, topic_id, student_id)
        learn_session = cls.get_or_create_session(session, topic_id, student_id, mode=mode)
        return cls._build_session_detail_response(learn_session, topic, unit, subject)

    @classmethod
    def _format_check_read(cls, check: UnderstandingCheck) -> UnderstandingCheckQuestionRead:
        options = []
        if check.options_json:
            try:
                options = json.loads(check.options_json)
            except Exception:
                options = []

        is_answered = check.student_answer is not None
        return UnderstandingCheckQuestionRead(
            id=check.id,
            question=check.question,
            options=options,
            answered=is_answered,
            student_answer=check.student_answer,
            is_correct=check.is_correct,
            feedback=check.feedback if is_answered else None,
            correct_answer=check.correct_answer if is_answered else None
        )

    @classmethod
    def _build_session_detail_response(
        cls,
        learn_session: LearningSession,
        topic: Topic,
        unit: Unit,
        subject: Subject
    ) -> LearningSessionDetailRead:
        explanation_parsed = None
        if learn_session.explanation:
            try:
                data = json.loads(learn_session.explanation)
                explanation_parsed = TopicExplanationResponse.model_validate(data)
            except Exception:
                explanation_parsed = None

        messages_read = [
            LearningMessageRead.model_validate(m) for m in (learn_session.messages or [])
        ]
        checks_read = [
            cls._format_check_read(c) for c in (learn_session.checks or [])
        ]

        return LearningSessionDetailRead(
            session_id=learn_session.id,
            topic_id=topic.id,
            topic_title=topic.title,
            unit_title=unit.title,
            subject_name=subject.name,
            mode=learn_session.mode,
            explanation=explanation_parsed,
            messages=messages_read,
            checks=checks_read,
            provenance=getattr(learn_session, "provenance", "unknown"),
            provider=getattr(learn_session, "provider", None),
            model=getattr(learn_session, "model", None),
            created_at=learn_session.created_at,
            updated_at=learn_session.updated_at
        )
