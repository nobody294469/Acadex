from typing import List
from fastapi import APIRouter, Depends, Query, Response
from sqlmodel import Session

from app.core.database import get_session
from app.models.student import Student
from app.schemas.visual_revision import (
    VisualFormatRecommendRequest,
    VisualFormatRecommendResponse,
    VisualRevisionGenerateRequest,
    VisualRevisionRead,
    VisualRevisionSummary,
    VisualRevisionUpdateRequest,
)
from app.services.auth_service import get_current_student
from app.services.visual_revision_service import VisualRevisionService

router = APIRouter(prefix="/visual-revisions", tags=["Visual Revision"])


@router.post("/recommend-format", response_model=VisualFormatRecommendResponse)
def recommend_visual_format(
    payload: VisualFormatRecommendRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return VisualRevisionService.recommend_format_for_scope(
        session=session,
        student_id=current_student.id,
        req=payload,
    )


@router.post("/generate", response_model=VisualRevisionRead)
async def generate_visual_revision(
    payload: VisualRevisionGenerateRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return await VisualRevisionService.generate_visual_revision(
        session=session,
        student_id=current_student.id,
        req=payload,
    )


@router.get("/subject/{subject_id}", response_model=List[VisualRevisionSummary])
def list_subject_visual_revisions(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return VisualRevisionService.list_for_subject(
        session=session,
        subject_id=subject_id,
        student_id=current_student.id,
    )


@router.get("/{revision_id}", response_model=VisualRevisionRead)
def get_visual_revision(
    revision_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return VisualRevisionService.get_by_id(
        session=session,
        revision_id=revision_id,
        student_id=current_student.id,
    )


@router.put("/{revision_id}", response_model=VisualRevisionRead)
def update_visual_revision(
    revision_id: int,
    payload: VisualRevisionUpdateRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return VisualRevisionService.update_revision(
        session=session,
        revision_id=revision_id,
        student_id=current_student.id,
        req=payload,
    )


@router.post("/{revision_id}/duplicate", response_model=VisualRevisionRead)
def duplicate_visual_revision(
    revision_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return VisualRevisionService.duplicate_revision(
        session=session,
        revision_id=revision_id,
        student_id=current_student.id,
    )


@router.delete("/{revision_id}")
def delete_visual_revision(
    revision_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return VisualRevisionService.delete_revision(
        session=session,
        revision_id=revision_id,
        student_id=current_student.id,
    )


@router.get("/{revision_id}/export")
async def export_visual_revision(
    revision_id: int,
    format: str = Query(default="png"),
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    raw_bytes, filename, media_type = await VisualRevisionService.export_revision(
        session=session,
        revision_id=revision_id,
        student_id=current_student.id,
        fmt=format,
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
