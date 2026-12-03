from typing import List, Optional
from fastapi import APIRouter, Depends, status
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from app.core.database import get_session
from app.models.student import Student
from app.schemas.study_guide import (
    GenerationPreviewResponse,
    StudyGuideCreateRequest,
    StudyGuideDetailRead,
    StudyGuideFollowUpRequest,
    StudyGuideMessageRead,
    StudyGuideSectionRead,
    StudyGuideSectionUpdateRequest,
    StudyGuideSummaryRead,
)
from app.services.auth_service import get_current_student
from app.services.study_guide_service import StudyGuideService

router = APIRouter(prefix="/study-guides", tags=["Study Guides (Multi-Scope Learn & Notes)"])


@router.post("/preview", response_model=GenerationPreviewResponse)
def preview_study_guide_plan(
    request: StudyGuideCreateRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return StudyGuideService.preview_plan(session, student, request)


@router.post("/generate", response_model=StudyGuideDetailRead, status_code=status.HTTP_201_CREATED)
async def create_and_generate_study_guide(
    request: StudyGuideCreateRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return await StudyGuideService.create_and_generate(session, student, request)


@router.get("/subject/{subject_id}", response_model=List[StudyGuideSummaryRead])
def list_subject_study_guides(
    subject_id: int,
    material_type: Optional[str] = None,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return StudyGuideService.list_guides(session, subject_id, student.id, material_type=material_type)


@router.get("/{guide_id}", response_model=StudyGuideDetailRead)
def get_study_guide(
    guide_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return StudyGuideService.get_guide(session, guide_id, student.id)


@router.post("/{guide_id}/resume", response_model=StudyGuideDetailRead)
async def resume_study_guide(
    guide_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return await StudyGuideService.resume_guide(session, guide_id, student)


@router.post("/{guide_id}/cancel", response_model=StudyGuideDetailRead)
def cancel_study_guide(
    guide_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return StudyGuideService.cancel_guide(session, guide_id, student.id)


@router.put("/{guide_id}/sections/{section_id}", response_model=StudyGuideSectionRead)
def update_study_guide_section(
    guide_id: int,
    section_id: int,
    payload: StudyGuideSectionUpdateRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return StudyGuideService.update_section(session, guide_id, section_id, student.id, payload)


@router.post("/{guide_id}/sections/{section_id}/regenerate", response_model=StudyGuideSectionRead)
async def regenerate_study_guide_section(
    guide_id: int,
    section_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return await StudyGuideService.regenerate_section(session, guide_id, section_id, student)


@router.delete("/{guide_id}", status_code=status.HTTP_200_OK)
def delete_study_guide(
    guide_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    StudyGuideService.delete_guide(session, guide_id, student.id)
    return {"ok": True, "message": "Study guide deleted."}


@router.get("/{guide_id}/messages", response_model=List[StudyGuideMessageRead])
def list_study_guide_messages(
    guide_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return StudyGuideService.list_messages(session, guide_id, student.id)


@router.post("/{guide_id}/follow-up", response_model=StudyGuideMessageRead)
async def ask_study_guide_follow_up(
    guide_id: int,
    payload: StudyGuideFollowUpRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return await StudyGuideService.ask_follow_up(session, guide_id, student, payload)


@router.get("/{guide_id}/export-html", response_class=HTMLResponse)
def export_study_guide_html(
    guide_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    html_doc = StudyGuideService.render_print_html(session, guide_id, student.id)
    return HTMLResponse(content=html_doc)
