from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.core.database import get_session
from app.services.auth_service import get_current_student
from app.models.student import Student
from app.schemas.dashboard import (
    DashboardOverviewResponse,
    PaginatedActivityResponse,
    SubjectProgressSummary,
    TopicProgressToggleRequest,
)
from app.services.dashboard_service import DashboardService
from app.services.progress_service import ProgressService

router = APIRouter(prefix="/dashboard", tags=["Dashboard & Progress"])


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    """Returns the authenticated student's complete dashboard overview (zero AI calls)."""
    return DashboardService.get_dashboard_overview(
        session=session,
        student_id=current_student.id,
    )


@router.get("/subjects/{subject_id}/progress", response_model=SubjectProgressSummary)
def get_subject_progress(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    """Returns consistent unit and topic progress for a specific subject."""
    return DashboardService.get_subject_progress(
        session=session,
        subject_id=subject_id,
        student_id=current_student.id,
    )


@router.get("/activity", response_model=PaginatedActivityResponse)
def get_student_activity(
    subject_id: Optional[int] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    """Returns paginated, deduplicated student activity history."""
    return DashboardService.get_paginated_activity(
        session=session,
        student_id=current_student.id,
        subject_id=subject_id,
        limit=limit,
        offset=offset,
    )


@router.post("/topics/{topic_id}/studied")
def toggle_topic_studied(
    topic_id: int,
    payload: TopicProgressToggleRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    """Explicitly marks or unmarks a topic as studied by the student."""
    progress = ProgressService.mark_topic_studied(
        session=session,
        student_id=current_student.id,
        topic_id=topic_id,
        studied=payload.studied,
    )
    return {
        "topic_id": progress.topic_id,
        "learning_status": progress.learning_status,
        "is_marked_studied": progress.is_marked_studied,
        "marked_studied_at": progress.marked_studied_at,
    }
