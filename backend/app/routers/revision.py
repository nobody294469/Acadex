from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session

from app.core.database import get_session
from app.services.auth_service import get_current_student
from app.models.student import Student
from app.schemas.revision import (
    RevisionSessionCreateRequest,
    RevisionSessionRead,
    RevisionListItem,
    UnderstandingCheckRead,
    UnderstandingCheckAnswerRequest,
    UnderstandingCheckAnswerResponse,
    PracticeAttemptRead,
    PracticeSubmitRequest,
)
from app.services.revision_service import RevisionService

router = APIRouter(tags=["Revision Engine"])


@router.post(
    "/subjects/{subject_id}/revisions",
    response_model=RevisionSessionRead,
    status_code=status.HTTP_201_CREATED
)
def create_revision_session(
    subject_id: int,
    request: RevisionSessionCreateRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Creates a syllabus-anchored revision session tied to subject, unit, and topic.
    Optional source: topic, weak_area, mistake.
    """
    created_model = RevisionService.create_revision_session(
        session=session,
        student_id=student.id,
        subject_id=subject_id,
        request=request
    )
    return RevisionService.get_revision_session_details(
        session=session,
        revision_id=created_model.id,
        student_id=student.id
    )


@router.get(
    "/subjects/{subject_id}/revisions",
    response_model=List[RevisionListItem],
    status_code=status.HTTP_200_OK
)
def list_subject_revisions(
    subject_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Returns student's revision history for a subject.
    """
    return RevisionService.list_subject_revisions(
        session=session,
        subject_id=subject_id,
        student_id=student.id
    )


@router.get(
    "/revisions/{revision_id}",
    response_model=RevisionSessionRead,
    status_code=status.HTTP_200_OK
)
def get_revision_session(
    revision_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Retrieves full revision session details including structured sections,
    understanding checks, and practice attempt.
    """
    return RevisionService.get_revision_session_details(
        session=session,
        revision_id=revision_id,
        student_id=student.id
    )


@router.post(
    "/revisions/{revision_id}/generate",
    response_model=RevisionSessionRead,
    status_code=status.HTTP_200_OK
)
async def generate_revision_content(
    revision_id: int,
    regenerate: bool = Query(default=False),
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Generates structured revision content via LLM. Idempotent: returns existing content
    if already generated unless regenerate=True.
    """
    return await RevisionService.generate_revision_content(
        session=session,
        revision_id=revision_id,
        student_id=student.id,
        regenerate=regenerate
    )


@router.post(
    "/revisions/{revision_id}/understanding-check",
    response_model=List[UnderstandingCheckRead],
    status_code=status.HTTP_200_OK
)
async def generate_understanding_checks(
    revision_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Generates or returns 2-3 quick comprehension checks for the topic.
    Idempotent: returns existing checks if already generated.
    """
    return await RevisionService.generate_understanding_checks(
        session=session,
        revision_id=revision_id,
        student_id=student.id
    )


@router.post(
    "/revisions/{revision_id}/understanding-check/{check_id}/answer",
    response_model=UnderstandingCheckAnswerResponse,
    status_code=status.HTTP_200_OK
)
def answer_understanding_check(
    revision_id: int,
    check_id: int,
    request: UnderstandingCheckAnswerRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Submits an answer to an understanding check and returns immediate feedback.
    """
    return RevisionService.answer_understanding_check(
        session=session,
        revision_id=revision_id,
        check_id=check_id,
        student_answer=request.student_answer,
        student_id=student.id
    )


@router.post(
    "/revisions/{revision_id}/practice",
    response_model=PracticeAttemptRead,
    status_code=status.HTTP_200_OK
)
async def generate_practice_questions(
    revision_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Generates 3 topic-scoped practice questions.
    Idempotent: returns existing practice attempt if already generated.
    Security: answer keys and explanations are omitted prior to submission.
    """
    return await RevisionService.generate_practice_questions(
        session=session,
        revision_id=revision_id,
        student_id=student.id
    )


@router.post(
    "/revisions/{revision_id}/practice/submit",
    response_model=PracticeAttemptRead,
    status_code=status.HTTP_200_OK
)
async def submit_practice(
    revision_id: int,
    request: PracticeSubmitRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Submits practice answers, evaluates deterministically and semantically,
    and returns full results with scores, feedback, and correct answers.
    """
    return await RevisionService.submit_practice(
        session=session,
        revision_id=revision_id,
        student_id=student.id,
        request=request
    )


@router.post(
    "/revisions/{revision_id}/complete",
    response_model=RevisionSessionRead,
    status_code=status.HTTP_200_OK
)
def complete_revision(
    revision_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Marks a revision session as completed.
    """
    return RevisionService.complete_revision(
        session=session,
        revision_id=revision_id,
        student_id=student.id
    )
