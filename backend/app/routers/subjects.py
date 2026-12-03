from typing import List, Optional
from fastapi import APIRouter, Depends, status, UploadFile, File, Form
from sqlmodel import Session
from app.core.database import get_session
from app.models.student import Student
from app.schemas.subject import (
    SubjectCreate,
    SubjectUpdate,
    SubjectRead,
    SubjectDetailRead,
    UnitCreate,
    UnitUpdate,
    UnitRead,
    TopicCreate,
    TopicUpdate,
    TopicRead,
    SyllabusConfirmInput,
    SubjectImportSyllabusInput,
    SubjectImportSyllabusResponse,
    UnitReorderInput,
    TopicReorderInput,
    TopicMoveInput,
)
from app.schemas.syllabus import (
    SyllabusExtractionResult,
    SyllabusTextExtractRequest,
)
from app.schemas.history import SubjectActivityTimelineResponse
from app.services.history_service import HistoryService
from app.services.auth_service import get_current_student
from app.services.subject_service import (
    build_subject_detail_read,
    get_subjects_for_student,
    get_subject_by_id_for_student,
    create_subject,
    create_subject_with_syllabus,
    update_subject,
    delete_subject,
    add_unit,
    update_unit,
    delete_unit,
    add_topic,
    update_topic,
    delete_topic,
    reorder_units,
    reorder_topics,
    move_topic,
    import_syllabus_into_subject,
)
from app.services.doc_parser import extract_text_from_document
from app.services.syllabus_service import extract_syllabus_from_text

router = APIRouter(tags=["Subjects, Units & Topics"])


# --- Syllabus Ingestion & Extraction ---

@router.post("/subjects/extract-text", response_model=SyllabusExtractionResult)
async def extract_from_pasted_text(
    payload: SyllabusTextExtractRequest,
    current_student: Student = Depends(get_current_student),
):
    """Extracts a structured Unit -> Topic hierarchy from raw syllabus text."""
    return await extract_syllabus_from_text(
        raw_text=payload.text,
        subject_name=payload.subject_name,
        page_range=payload.page_range,
    )


@router.post("/subjects/extract-file", response_model=SyllabusExtractionResult)
async def extract_from_uploaded_document(
    file: UploadFile = File(...),
    subject_name: Optional[str] = Form(None),
    page_range: Optional[str] = Form(None),
    current_student: Student = Depends(get_current_student),
):
    """Extracts text from PDF/DOCX and extracts structured Unit -> Topic hierarchy."""
    file_bytes = await file.read()
    raw_text = extract_text_from_document(
        filename=file.filename or "",
        content=file_bytes,
    )
    return await extract_syllabus_from_text(
        raw_text=raw_text,
        subject_name=subject_name,
        page_range=page_range,
    )


# --- Subjects ---

@router.get("/subjects", response_model=List[SubjectRead])
def list_subjects(
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return get_subjects_for_student(session, current_student.id)


@router.post("/subjects", response_model=SubjectRead, status_code=status.HTTP_201_CREATED)
def create_new_subject(
    subject_in: SubjectCreate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    subject = create_subject(session, current_student.id, subject_in)
    return SubjectRead(
        id=subject.id,
        student_id=subject.student_id,
        name=subject.name,
        course_code=subject.course_code,
        description=subject.description,
        created_at=subject.created_at,
        updated_at=subject.updated_at,
        unit_count=0,
        topic_count=0,
    )


@router.post("/subjects/confirm", response_model=SubjectDetailRead, status_code=status.HTTP_201_CREATED)
def confirm_subject_syllabus(
    data: SyllabusConfirmInput,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    subject = create_subject_with_syllabus(session, current_student.id, data)
    return build_subject_detail_read(subject)


@router.get("/subjects/{subject_id}", response_model=SubjectDetailRead)
def get_subject_detail(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    subject = get_subject_by_id_for_student(session, subject_id, current_student.id)
    return build_subject_detail_read(subject)


@router.put("/subjects/{subject_id}", response_model=SubjectRead)
@router.patch("/subjects/{subject_id}", response_model=SubjectRead)
def update_existing_subject(
    subject_id: int,
    subject_in: SubjectUpdate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    subject = update_subject(session, subject_id, current_student.id, subject_in)
    unit_count = len(subject.units)
    topic_count = sum(len(u.topics) for u in subject.units)
    return SubjectRead(
        id=subject.id,
        student_id=subject.student_id,
        name=subject.name,
        course_code=subject.course_code,
        description=subject.description,
        created_at=subject.created_at,
        updated_at=subject.updated_at,
        unit_count=unit_count,
        topic_count=topic_count,
    )


@router.post("/subjects/{subject_id}/import-syllabus", response_model=SubjectImportSyllabusResponse)
def import_syllabus_to_existing_subject(
    subject_id: int,
    payload: SubjectImportSyllabusInput,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return import_syllabus_into_subject(session, subject_id, current_student.id, payload)


@router.delete("/subjects/{subject_id}", status_code=status.HTTP_200_OK)
def remove_subject(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    delete_subject(session, subject_id, current_student.id)
    return {"ok": True, "message": "Subject and all associated data deleted successfully."}


# --- Units ---

@router.post("/subjects/{subject_id}/units", response_model=UnitRead, status_code=status.HTTP_201_CREATED)
def add_unit_to_subject(
    subject_id: int,
    unit_in: UnitCreate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return add_unit(session, subject_id, current_student.id, unit_in)


@router.put("/subjects/{subject_id}/units/reorder", response_model=List[UnitRead])
def reorder_subject_units(
    subject_id: int,
    payload: UnitReorderInput,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return reorder_units(session, subject_id, current_student.id, payload.unit_ids)


@router.put("/units/{unit_id}", response_model=UnitRead)
@router.patch("/units/{unit_id}", response_model=UnitRead)
def update_existing_unit(
    unit_id: int,
    unit_in: UnitUpdate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return update_unit(session, unit_id, current_student.id, unit_in)


@router.delete("/units/{unit_id}", status_code=status.HTTP_200_OK)
def remove_unit(
    unit_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    delete_unit(session, unit_id, current_student.id)
    return {"ok": True, "message": "Unit deleted successfully."}


# --- Topics ---

@router.post("/units/{unit_id}/topics", response_model=TopicRead, status_code=status.HTTP_201_CREATED)
def add_topic_to_unit(
    unit_id: int,
    topic_in: TopicCreate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return add_topic(session, unit_id, current_student.id, topic_in)


@router.put("/units/{unit_id}/topics/reorder", response_model=List[TopicRead])
def reorder_unit_topics(
    unit_id: int,
    payload: TopicReorderInput,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return reorder_topics(session, unit_id, current_student.id, payload.topic_ids)


@router.put("/topics/{topic_id}", response_model=TopicRead)
@router.patch("/topics/{topic_id}", response_model=TopicRead)
def update_existing_topic(
    topic_id: int,
    topic_in: TopicUpdate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return update_topic(session, topic_id, current_student.id, topic_in)


@router.post("/topics/{topic_id}/move", response_model=TopicRead)
def move_topic_between_units(
    topic_id: int,
    payload: TopicMoveInput,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return move_topic(
        session,
        topic_id,
        current_student.id,
        payload.target_unit_id,
        payload.target_order,
    )


@router.delete("/topics/{topic_id}", status_code=status.HTTP_200_OK)
def remove_topic(
    topic_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    delete_topic(session, topic_id, current_student.id)
    return {"ok": True, "message": "Topic deleted successfully."}


@router.get("/subjects/{subject_id}/history", response_model=SubjectActivityTimelineResponse, status_code=status.HTTP_200_OK)
def get_subject_activity_timeline(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    """Retrieves deterministic general academic activity timeline for the subject."""
    return HistoryService.get_subject_activity_timeline(session, subject_id, current_student.id)
