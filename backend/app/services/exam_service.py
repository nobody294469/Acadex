import json
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.clock import get_clock
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt, AttemptAnswer
from app.schemas.attempt import (
    AttemptStatus,
    ExamQuestionRead,
    ExamAttemptTiming,
    ExamAttemptDetail,
    AttemptAnswerRead,
    ExamSubmissionResponse,
)

logger = logging.getLogger("study.exam_engine")


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class ExamService:
    @staticmethod
    def reconcile_attempt_state(
        attempt: ExamAttempt,
        session: Session,
        commit: bool = False
    ) -> ExamAttemptTiming:
        """
        Server-authoritative timer calculation.
        Elapsed = (now - started_at) - accumulated_paused_seconds.
        Remaining = time_limit_seconds - elapsed.
        Automatically transitions to auto_submitted if remaining <= 0.
        """
        now = ensure_utc(get_clock().now())
        started_at = ensure_utc(attempt.started_at)
        paused_at = ensure_utc(attempt.paused_at) if attempt.paused_at else None
        submitted_at = ensure_utc(attempt.submitted_at) if attempt.submitted_at else None

        remaining_seconds = 0

        if attempt.status == AttemptStatus.IN_PROGRESS.value:
            elapsed_seconds = (now - started_at).total_seconds() - attempt.accumulated_paused_seconds
            remaining = int(attempt.time_limit_seconds - elapsed_seconds)
            if remaining <= 0:
                logger.info(f"ExamAttempt {attempt.id} expired: auto-submitting.")
                attempt.status = AttemptStatus.AUTO_SUBMITTED.value
                attempt.submitted_at = now
                submitted_at = now
                remaining_seconds = 0
                if commit:
                    session.add(attempt)
                    session.commit()
            else:
                remaining_seconds = remaining

        elif attempt.status == AttemptStatus.PAUSED.value:
            if paused_at:
                elapsed_seconds = (paused_at - started_at).total_seconds() - attempt.accumulated_paused_seconds
                remaining = int(attempt.time_limit_seconds - elapsed_seconds)
                remaining_seconds = max(0, remaining)
            else:
                remaining_seconds = 0

        elif attempt.status in (AttemptStatus.SUBMITTED.value, AttemptStatus.AUTO_SUBMITTED.value):
            remaining_seconds = 0

        return ExamAttemptTiming(
            server_now=now,
            status=attempt.status,
            started_at=started_at,
            paused_at=paused_at,
            submitted_at=submitted_at,
            time_limit_seconds=attempt.time_limit_seconds,
            accumulated_paused_seconds=attempt.accumulated_paused_seconds,
            remaining_seconds=remaining_seconds,
        )

    @classmethod
    def start_or_get_active_attempt(
        cls,
        session: Session,
        test_id: int,
        student_id: int
    ) -> ExamAttemptDetail:
        """
        Starts a new exam attempt or returns the existing active attempt.
        Strictly enforces test readiness and the one-attempt policy.
        """
        test = session.get(Test, test_id)
        if not test:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Test not found")
        if test.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this test")

        # 1. Readiness checks
        if test.generation_status != "completed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot start exam: Question generation is '{test.generation_status}'. Must be 'completed'."
            )

        questions = session.exec(
            select(Question)
            .where(Question.test_id == test.id)
            .order_by(Question.slot_index)
        ).all()

        if len(questions) != test.total_questions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Cannot start exam: Test configuration requires {test.total_questions} questions, "
                    f"but {len(questions)} were generated."
                )
            )

        total_marks = sum(q.marks for q in questions)
        if total_marks != test.total_marks:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Cannot start exam: Test configuration requires {test.total_marks} marks, "
                    f"but generated questions total {total_marks} marks."
                )
            )

        # 2. Check existing attempt
        existing_attempt = session.exec(
            select(ExamAttempt).where(
                ExamAttempt.test_id == test_id,
                ExamAttempt.student_id == student_id
            )
        ).first()

        if existing_attempt:
            # Reconcile existing attempt
            cls.reconcile_attempt_state(existing_attempt, session, commit=True)
            if existing_attempt.status in (AttemptStatus.IN_PROGRESS.value, AttemptStatus.PAUSED.value):
                logger.info(f"Returning existing active ExamAttempt {existing_attempt.id} for Test {test_id}.")
                return cls.get_attempt_detail(session, existing_attempt.id, student_id)
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This test has already been submitted and cannot be retaken."
                )

        # 3. Create new attempt
        now = ensure_utc(get_clock().now())
        time_limit_sec = test.time_limit_mins * 60

        new_attempt = ExamAttempt(
            test_id=test.id,
            student_id=student_id,
            status=AttemptStatus.IN_PROGRESS.value,
            started_at=now,
            time_limit_seconds=time_limit_sec,
            accumulated_paused_seconds=0,
            paused_at=None,
            submitted_at=None,
        )
        session.add(new_attempt)
        session.commit()
        session.refresh(new_attempt)

        from app.services.progress_service import ProgressService
        ProgressService.on_test_started(
            session=session,
            student_id=student_id,
            subject_id=test.subject_id,
            test_id=test.id,
            attempt_id=new_attempt.id,
            test_title=test.title,
        )

        logger.info(f"Started new ExamAttempt {new_attempt.id} for Test {test_id} (time limit: {time_limit_sec}s).")
        return cls.get_attempt_detail(session, new_attempt.id, student_id)

    @classmethod
    def get_attempt_detail(
        cls,
        session: Session,
        attempt_id: int,
        student_id: int
    ) -> ExamAttemptDetail:
        """
        Retrieves full exam attempt state with exam-safe questions (no answers/rubrics)
        and student's saved answers.
        """
        attempt = session.get(ExamAttempt, attempt_id)
        if not attempt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam attempt not found")
        if attempt.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this attempt")

        timing = cls.reconcile_attempt_state(attempt, session, commit=True)
        test = session.get(Test, attempt.test_id)

        # Fetch questions in stable slot order
        questions = session.exec(
            select(Question)
            .where(Question.test_id == attempt.test_id)
            .order_by(Question.slot_index)
        ).all()

        exam_questions: List[ExamQuestionRead] = []
        for q in questions:
            options = json.loads(q.options_json) if q.options_json else None
            exam_questions.append(
                ExamQuestionRead(
                    id=q.id,
                    slot_index=q.slot_index,
                    question_type=q.question_type,
                    difficulty=q.difficulty,
                    marks=q.marks,
                    question_text=q.question_text,
                    options=options
                )
            )

        # Fetch existing answers
        saved_answers = session.exec(
            select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
        ).all()

        answers_map: Dict[int, Optional[str]] = {a.question_id: a.answer_text for a in saved_answers}
        answered_count = sum(1 for a in saved_answers if a.answer_text is not None and a.answer_text.strip() != "")

        return ExamAttemptDetail(
            id=attempt.id,
            test_id=attempt.test_id,
            test_title=test.title if test else "Exam Assessment",
            student_id=attempt.student_id,
            status=attempt.status,
            timing=timing,
            total_questions=len(exam_questions),
            answered_count=answered_count,
            questions=exam_questions,
            answers=answers_map,
        )

    @classmethod
    def pause_attempt(
        cls,
        session: Session,
        attempt_id: int,
        student_id: int
    ) -> ExamAttemptDetail:
        """
        Pauses an active attempt. Freezes the timer.
        """
        attempt = session.get(ExamAttempt, attempt_id)
        if not attempt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam attempt not found")
        if attempt.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this attempt")

        # Reconcile first
        timing = cls.reconcile_attempt_state(attempt, session, commit=True)
        if attempt.status in (AttemptStatus.SUBMITTED.value, AttemptStatus.AUTO_SUBMITTED.value):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Exam has already expired or been submitted; cannot pause."
            )

        if attempt.status == AttemptStatus.PAUSED.value:
            return cls.get_attempt_detail(session, attempt_id, student_id)

        now = ensure_utc(get_clock().now())
        attempt.status = AttemptStatus.PAUSED.value
        attempt.paused_at = now
        attempt.updated_at = now
        session.add(attempt)
        session.commit()
        session.refresh(attempt)

        logger.info(f"ExamAttempt {attempt_id} paused at {now.isoformat()}.")
        return cls.get_attempt_detail(session, attempt_id, student_id)

    @classmethod
    def resume_attempt(
        cls,
        session: Session,
        attempt_id: int,
        student_id: int
    ) -> ExamAttemptDetail:
        """
        Resumes a paused attempt. Calculates pause duration and extends accumulated_paused_seconds.
        """
        attempt = session.get(ExamAttempt, attempt_id)
        if not attempt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam attempt not found")
        if attempt.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this attempt")

        if attempt.status == AttemptStatus.IN_PROGRESS.value:
            return cls.get_attempt_detail(session, attempt_id, student_id)

        if attempt.status != AttemptStatus.PAUSED.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot resume attempt in '{attempt.status}' state."
            )

        now = ensure_utc(get_clock().now())
        if attempt.paused_at:
            paused_at = ensure_utc(attempt.paused_at)
            pause_duration = int((now - paused_at).total_seconds())
            attempt.accumulated_paused_seconds += max(0, pause_duration)

        attempt.paused_at = None
        attempt.status = AttemptStatus.IN_PROGRESS.value
        attempt.updated_at = now
        session.add(attempt)
        session.commit()
        session.refresh(attempt)

        logger.info(f"ExamAttempt {attempt_id} resumed. Total paused: {attempt.accumulated_paused_seconds}s.")
        return cls.get_attempt_detail(session, attempt_id, student_id)

    @classmethod
    def save_answer(
        cls,
        session: Session,
        attempt_id: int,
        question_id: int,
        answer_text: Optional[str],
        student_id: int
    ) -> AttemptAnswerRead:
        """
        Persists an answer for a question in an in-progress attempt.
        Reconciles timer first: if expired, auto-submits and rejects save.
        """
        attempt = session.get(ExamAttempt, attempt_id)
        if not attempt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam attempt not found")
        if attempt.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this attempt")

        # Timer reconciliation
        cls.reconcile_attempt_state(attempt, session, commit=True)
        if attempt.status in (AttemptStatus.SUBMITTED.value, AttemptStatus.AUTO_SUBMITTED.value):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Exam time has expired or test is submitted; answers can no longer be saved."
            )

        if attempt.status != AttemptStatus.IN_PROGRESS.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot save answer while exam is {attempt.status}."
            )

        # Question verification
        question = session.get(Question, question_id)
        if not question or question.test_id != attempt.test_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Question does not belong to this test."
            )

        now = ensure_utc(get_clock().now())

        # Upsert answer
        existing_answer = session.exec(
            select(AttemptAnswer).where(
                AttemptAnswer.attempt_id == attempt.id,
                AttemptAnswer.question_id == question_id
            )
        ).first()

        if existing_answer:
            existing_answer.answer_text = answer_text
            existing_answer.updated_at = now
            session.add(existing_answer)
            session.commit()
            session.refresh(existing_answer)
            return AttemptAnswerRead(
                question_id=question_id,
                answer_text=existing_answer.answer_text,
                saved_at=existing_answer.updated_at
            )
        else:
            new_answer = AttemptAnswer(
                attempt_id=attempt.id,
                question_id=question_id,
                answer_text=answer_text,
                saved_at=now,
                updated_at=now
            )
            session.add(new_answer)
            session.commit()
            session.refresh(new_answer)
            return AttemptAnswerRead(
                question_id=question_id,
                answer_text=new_answer.answer_text,
                saved_at=new_answer.saved_at
            )

    @classmethod
    def submit_attempt(
        cls,
        session: Session,
        attempt_id: int,
        student_id: int
    ) -> ExamSubmissionResponse:
        """
        Manually submits an active attempt.
        Reconciles timer: if expired, transitions to auto_submitted. Otherwise submitted.
        Prevents further modifications.
        """
        attempt = session.get(ExamAttempt, attempt_id)
        if not attempt:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam attempt not found")
        if attempt.student_id != student_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this attempt")

        now = ensure_utc(get_clock().now())

        # If already submitted
        if attempt.status in (AttemptStatus.SUBMITTED.value, AttemptStatus.AUTO_SUBMITTED.value):
            total_q = session.exec(
                select(Question).where(Question.test_id == attempt.test_id)
            ).all()
            answers = session.exec(
                select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
            ).all()
            answered_q = sum(1 for a in answers if a.answer_text is not None and a.answer_text.strip() != "")
            return ExamSubmissionResponse(
                attempt_id=attempt.id,
                test_id=attempt.test_id,
                status=attempt.status,
                submitted_at=attempt.submitted_at or now,
                total_questions=len(total_q),
                answered_questions=answered_q,
                message="Test already submitted."
            )

        timing = cls.reconcile_attempt_state(attempt, session, commit=False)
        if timing.remaining_seconds <= 0:
            attempt.status = AttemptStatus.AUTO_SUBMITTED.value
        else:
            attempt.status = AttemptStatus.SUBMITTED.value

        attempt.submitted_at = now
        attempt.updated_at = now
        session.add(attempt)
        session.commit()
        session.refresh(attempt)

        total_questions = session.exec(
            select(Question).where(Question.test_id == attempt.test_id)
        ).all()
        answers = session.exec(
            select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
        ).all()
        answered_q = sum(1 for a in answers if a.answer_text is not None and a.answer_text.strip() != "")

        logger.info(
            f"ExamAttempt {attempt_id} successfully submitted with status '{attempt.status}'. "
            f"Answered: {answered_q}/{len(total_questions)}."
        )

        return ExamSubmissionResponse(
            attempt_id=attempt.id,
            test_id=attempt.test_id,
            status=attempt.status,
            submitted_at=attempt.submitted_at,
            total_questions=len(total_questions),
            answered_questions=answered_q,
            message="Test submitted successfully."
        )
