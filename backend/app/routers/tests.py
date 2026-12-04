import logging
from typing import List
from fastapi import APIRouter, Depends, status
from sqlmodel import Session

logger = logging.getLogger(__name__)

from app.core.database import get_session
from app.services.auth_service import get_current_student
from app.models.student import Student
from app.schemas.test import (
    TestConfigureRequest,
    TestDistributionPlan,
    TestRead,
    TestListItem,
    TestHistoryItem,
)
from app.schemas.question import (
    QuestionRead,
    TestGenerationResponse,
)
from app.schemas.attempt import (
    ExamAttemptDetail,
    AttemptAnswerSaveRequest,
    AttemptAnswerRead,
    ExamSubmissionResponse,
)
from app.services.test_service import TestService
from app.services.question_generator_service import QuestionGeneratorService
from app.services.exam_service import ExamService
from app.schemas.evaluation import EvaluationResultRead, QuestionEvaluationItem
from app.services.evaluation_service import evaluate_attempt, get_attempt_results
from app.services.mistake_service import MistakeService
from app.services.dashboard_service import DashboardService

router = APIRouter(tags=["Tests"])


@router.get("/subjects/{subject_id}/practice/targets")
def get_targeted_practice_options(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    """Returns evidence-based targeted practice topic buckets for this subject."""
    summary = DashboardService.get_subject_progress(session, subject_id, current_student.id)
    weak_topics = []
    mistake_topics = []
    unassessed_topics = []
    revision_due_topics = []

    for unit in summary.units:
        for t in unit.topics:
            if t.is_weak:
                weak_topics.append({
                    "topic_id": t.topic_id,
                    "title": t.title,
                    "unit_id": t.unit_id,
                    "score_percentage": t.score_percentage,
                    "mistake_count": t.mistake_count,
                })
            if t.mistake_count > 0:
                mistake_topics.append({
                    "topic_id": t.topic_id,
                    "title": t.title,
                    "unit_id": t.unit_id,
                    "mistake_count": t.mistake_count,
                })
            if t.evidence_level == "unassessed":
                unassessed_topics.append({
                    "topic_id": t.topic_id,
                    "title": t.title,
                    "unit_id": t.unit_id,
                })
            if t.revision_due:
                revision_due_topics.append({
                    "topic_id": t.topic_id,
                    "title": t.title,
                    "unit_id": t.unit_id,
                    "revision_due_reason": t.revision_due_reason,
                })

    return {
        "subject_id": subject_id,
        "weak_topic_ids": [t["topic_id"] for t in weak_topics],
        "weak_topics": weak_topics,
        "mistake_topic_ids": [t["topic_id"] for t in mistake_topics],
        "mistake_topics": mistake_topics,
        "unassessed_topic_ids": [t["topic_id"] for t in unassessed_topics],
        "unassessed_topics": unassessed_topics,
        "revision_due_topic_ids": [t["topic_id"] for t in revision_due_topics],
        "revision_due_topics": revision_due_topics,
    }


@router.post(
    "/subjects/{subject_id}/tests/preview",
    response_model=TestDistributionPlan,
    status_code=status.HTTP_200_OK
)
def preview_test_distribution(
    subject_id: int,
    request: TestConfigureRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Validates test configuration and returns deterministic question/marks distribution preview without saving."""
    return TestService.preview_test_distribution(session, subject_id, student.id, request)


@router.post(
    "/subjects/{subject_id}/tests",
    response_model=TestRead,
    status_code=status.HTTP_201_CREATED
)
def create_test_configuration(
    subject_id: int,
    request: TestConfigureRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Validates configuration, calculates deterministic distribution plan, and persists the test."""
    return TestService.create_test_configuration(session, subject_id, student, request)


@router.get(
    "/subjects/{subject_id}/tests",
    response_model=List[TestListItem],
    status_code=status.HTTP_200_OK
)
def list_subject_tests(
    subject_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Lists all configured tests for the subject owned by the authenticated student."""
    return TestService.list_tests_for_subject(session, subject_id, student.id)


@router.get(
    "/tests/{test_id}",
    response_model=TestRead,
    status_code=status.HTTP_200_OK
)
def get_test(
    test_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Retrieves full test configuration and distribution plan by ID for the authenticated student."""
    return TestService.get_test_by_id(session, test_id, student.id)


@router.get(
    "/subjects/{subject_id}/tests/history",
    response_model=List[TestHistoryItem],
    status_code=status.HTTP_200_OK
)
def get_subject_test_history(
    subject_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Retrieves all historical test attempts and exam results for the subject."""
    return TestService.list_test_history(session, subject_id, student.id)


@router.delete(
    "/tests/{test_id}",
    status_code=status.HTTP_200_OK
)
def delete_test(
    test_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Deletes an unattempted test, or archives a test with historical attempts to preserve history."""
    return TestService.delete_test(session, test_id, student.id)


@router.post(
    "/tests/{test_id}/generate",
    response_model=TestGenerationResponse,
    status_code=status.HTTP_200_OK
)
async def generate_test_questions(
    test_id: int,
    force_regenerate: bool = False,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Generates, validates, and persists syllabus-anchored exam questions for the configured test."""
    return await QuestionGeneratorService.generate_test_questions(
        session=session,
        test_id=test_id,
        student_id=student.id,
        force_regenerate=force_regenerate
    )


@router.get(
    "/tests/{test_id}/questions",
    response_model=List[QuestionRead],
    status_code=status.HTTP_200_OK
)
def get_test_questions(
    test_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Retrieves all approved questions for a test owned by the authenticated student."""
    return QuestionGeneratorService.get_test_questions(
        session=session,
        test_id=test_id,
        student_id=student.id
    )


# ===========================================================================
# Phase 5C: Exam Attempt Engine Endpoints
# ===========================================================================

@router.post(
    "/tests/{test_id}/attempts",
    response_model=ExamAttemptDetail,
    status_code=status.HTTP_200_OK
)
def start_or_resume_exam_attempt(
    test_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Starts a new exam attempt or returns the existing active attempt.
    Verifies student ownership, test readiness, and the one-attempt policy.
    """
    return ExamService.start_or_get_active_attempt(
        session=session,
        test_id=test_id,
        student_id=student.id
    )


@router.get(
    "/attempts/{attempt_id}",
    response_model=ExamAttemptDetail,
    status_code=status.HTTP_200_OK
)
def get_exam_attempt(
    attempt_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Retrieves full exam attempt state with exam-safe questions (no answers/rubrics)
    and student's saved answers. Reconciles server timer.
    """
    return ExamService.get_attempt_detail(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )


@router.post(
    "/attempts/{attempt_id}/pause",
    response_model=ExamAttemptDetail,
    status_code=status.HTTP_200_OK
)
def pause_exam_attempt(
    attempt_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Pauses an in-progress exam attempt, freezing the server timer.
    """
    return ExamService.pause_attempt(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )


@router.post(
    "/attempts/{attempt_id}/resume",
    response_model=ExamAttemptDetail,
    status_code=status.HTTP_200_OK
)
def resume_exam_attempt(
    attempt_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Resumes a paused exam attempt, recording paused duration into accumulated_paused_seconds.
    """
    return ExamService.resume_attempt(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )


@router.put(
    "/attempts/{attempt_id}/answers/{question_id}",
    response_model=AttemptAnswerRead,
    status_code=status.HTTP_200_OK
)
def save_exam_answer(
    attempt_id: int,
    question_id: int,
    payload: AttemptAnswerSaveRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Saves or updates a student's answer to a question during an active exam attempt.
    Reconciles timer first: if expired, auto-submits and rejects save.
    """
    return ExamService.save_answer(
        session=session,
        attempt_id=attempt_id,
        question_id=question_id,
        answer_text=payload.answer_text,
        student_id=student.id
    )


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=ExamSubmissionResponse,
    status_code=status.HTTP_200_OK
)
def submit_exam_attempt(
    attempt_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Manually submits an active exam attempt, finalizing submitted_at and locking answers.
    """
    return ExamService.submit_attempt(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )


@router.post(
    "/attempts/{attempt_id}/evaluate",
    response_model=EvaluationResultRead,
    status_code=status.HTTP_200_OK
)
async def evaluate_exam_attempt_endpoint(
    attempt_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Evaluates a submitted or auto-submitted exam attempt.
    Executes deterministic evaluation for MCQ and Numerical,
    and rubric-based semantic evaluation for Short and Long answers.
    """
    await evaluate_attempt(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )
    sync_error = None
    try:
        MistakeService.sync_mistakes_for_attempt(
            session=session,
            attempt_id=attempt_id,
            student_id=student.id
        )
    except Exception as exc:
        sync_error = (
            f"Evaluation completed, but mistake synchronization encountered an error: {type(exc).__name__}. "
            f"You can retry synchronization via /attempts/{attempt_id}/mistakes/sync."
        )
        logger.error(
            "Mistake synchronization failed for attempt_id=%d, student_id=%d: %s",
            attempt_id,
            student.id,
            type(exc).__name__
        )

    results = get_attempt_results(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )
    if sync_error:
        results.mistakes_synced = False
        results.error_message = sync_error
    return results


@router.get(
    "/attempts/{attempt_id}/results",
    response_model=EvaluationResultRead,
    status_code=status.HTTP_200_OK
)
def get_exam_attempt_results_endpoint(
    attempt_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Retrieves evaluation results, question-level breakdown, and feedback for an exam attempt.
    """
    return get_attempt_results(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )


@router.get(
    "/attempts/{attempt_id}/evaluations",
    response_model=List[QuestionEvaluationItem],
    status_code=status.HTTP_200_OK
)
def get_exam_attempt_evaluations_endpoint(
    attempt_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Retrieves the list of question evaluations for an exam attempt.
    """
    results = get_attempt_results(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )
    return results.question_evaluations


