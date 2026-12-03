from typing import List, Optional
from fastapi import APIRouter, Depends, status
from sqlmodel import Session

from app.core.database import get_session
from app.services.auth_service import get_current_student
from app.models.student import Student
from app.schemas.note import (
    NoteGenerateRequest,
    NoteUpdateRequest,
    NoteRead,
    NoteListItem,
)
from app.services.note_service import NoteService

router = APIRouter(prefix="/notes", tags=["Notes"])


@router.post("/generate", response_model=NoteRead, status_code=status.HTTP_200_OK)
async def generate_or_get_note(
    request: NoteGenerateRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Generates a structured syllabus-anchored note or retrieves existing note.
    Supports force_regenerate=True to replace previous generation cleanly."""
    return await NoteService.generate_or_get_note(session, student, request)


@router.get("/{note_id}", response_model=NoteRead)
def get_note(
    note_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Retrieves full structured note by ID for the authenticated student."""
    return NoteService.get_note_by_id(session, note_id, student.id)


@router.put("/{note_id}", response_model=NoteRead)
def update_note(
    note_id: int,
    request: NoteUpdateRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Updates and saves student edits to a note, marking is_edited=True."""
    return NoteService.update_note(session, note_id, student.id, request)


@router.delete("/{note_id}", status_code=status.HTTP_200_OK)
def delete_note(
    note_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Deletes a note owned by the authenticated student."""
    NoteService.delete_note(session, note_id, student.id)
    return {"ok": True, "message": "Note deleted successfully."}


@router.get("/subject/{subject_id}", response_model=List[NoteListItem])
def list_subject_notes(
    subject_id: int,
    unit_id: Optional[int] = None,
    topic_id: Optional[int] = None,
    note_type: Optional[str] = None,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Lists all study notes for a specific subject, optionally filtered by unit, topic, or note type."""
    return NoteService.list_notes_for_subject(
        session=session,
        subject_id=subject_id,
        student_id=student.id,
        unit_id=unit_id,
        topic_id=topic_id,
        note_type=note_type
    )
