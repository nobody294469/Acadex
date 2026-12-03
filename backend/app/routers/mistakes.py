from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session

from app.core.database import get_session
from app.services.auth_service import get_current_student
from app.models.student import Student
from app.schemas.mistake import (
    MistakeRead,
    MistakeListItem,
    MistakeSyncResponse,
    SubjectWeakAreasResponse,
    MistakeBankResponse,
)
from app.services.mistake_service import MistakeService
from app.services.weak_area_service import WeakAreaService

router = APIRouter(tags=["Mistakes & Weak Areas"])


@router.post(
    "/attempts/{attempt_id}/mistakes/sync",
    response_model=MistakeSyncResponse,
    status_code=status.HTTP_200_OK
)
def sync_attempt_mistakes(
    attempt_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Synchronizes / reconciles mistake records from a completed attempt evaluation.
    Requires attempt to be submitted and evaluation_status == 'completed'.
    Idempotent.
    """
    return MistakeService.sync_mistakes_for_attempt(
        session=session,
        attempt_id=attempt_id,
        student_id=student.id
    )


@router.get(
    "/subjects/{subject_id}/mistakes",
    response_model=List[MistakeListItem],
    status_code=status.HTTP_200_OK
)
def list_subject_mistakes(
    subject_id: int,
    unit_id: Optional[int] = Query(default=None),
    topic_id: Optional[int] = Query(default=None),
    mistake_type: Optional[str] = Query(default=None),
    question_type: Optional[str] = Query(default=None),
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Returns student mistakes for a given subject with optional filters:
    unit_id, topic_id, mistake_type, question_type.
    """
    return MistakeService.get_subject_mistakes(
        session=session,
        subject_id=subject_id,
        student_id=student.id,
        unit_id=unit_id,
        topic_id=topic_id,
        mistake_type=mistake_type,
        question_type=question_type
    )


@router.get(
    "/subjects/{subject_id}/mistakes/bank",
    response_model=MistakeBankResponse,
    status_code=status.HTTP_200_OK
)
def get_subject_mistake_bank(
    subject_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Returns aggregated Mistake Bank for a given subject grouped by topic.
    """
    return MistakeService.get_mistake_bank(
        session=session,
        subject_id=subject_id,
        student_id=student.id
    )


@router.get(
    "/subjects/{subject_id}/weak-areas",
    response_model=SubjectWeakAreasResponse,
    status_code=status.HTTP_200_OK
)
def get_subject_weak_areas(
    subject_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Returns deterministic topic-level weak-area analysis for a subject.
    """
    return WeakAreaService.get_subject_weak_areas(
        session=session,
        subject_id=subject_id,
        student_id=student.id
    )


@router.get(
    "/mistakes/{mistake_id}",
    response_model=MistakeRead,
    status_code=status.HTTP_200_OK
)
def get_mistake_detail(
    mistake_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """
    Returns detailed mistake information including question context and snapshots.
    Enforces student ownership.
    """
    return MistakeService.get_mistake_detail(
        session=session,
        mistake_id=mistake_id,
        student_id=student.id
    )
