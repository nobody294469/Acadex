import json
from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlmodel import Session

from app.core.database import get_session
from app.models.student import Student
from app.models.study_material import StudyMaterial, StudyMaterialPassage
from app.schemas.study_material import (
    StudyMaterialBatchUploadError,
    StudyMaterialBatchUploadResponse,
    StudyMaterialPassageRead,
    StudyMaterialRead,
    StudyMaterialSearchRequest,
    StudyMaterialSearchResponse,
    StudyMaterialUpdateRequest,
)
from app.services.auth_service import get_current_student
from app.services.storage import get_storage
from app.services.study_material_extractor import extract_pdf_page_images
from app.services.study_material_service import StudyMaterialService

router = APIRouter(tags=["Study Materials"])


def _to_material_read(mat: StudyMaterial) -> StudyMaterialRead:
    warnings: List[str] = []
    if mat.warnings_json:
        try:
            parsed = json.loads(mat.warnings_json)
            if isinstance(parsed, list):
                warnings = [str(w) for w in parsed]
        except Exception:
            warnings = []
    return StudyMaterialRead(
        id=mat.id,
        subject_id=mat.subject_id,
        unit_id=mat.unit_id,
        topic_id=mat.topic_id,
        title=mat.title,
        original_filename=mat.original_filename,
        resource_type=mat.resource_type,
        mime_type=mat.mime_type,
        file_ext=mat.file_ext,
        file_size_bytes=mat.file_size_bytes,
        content_hash=mat.content_hash,
        processing_status=mat.processing_status,
        extraction_version=mat.extraction_version,
        page_or_slide_count=mat.page_or_slide_count,
        passage_count=mat.passage_count,
        non_text_count=mat.non_text_count,
        warnings=warnings,
        error_message=mat.error_message,
        created_at=mat.created_at,
        updated_at=mat.updated_at,
    )


def _to_passage_read(p: StudyMaterialPassage) -> StudyMaterialPassageRead:
    return StudyMaterialPassageRead(
        id=p.id,
        material_id=p.material_id,
        unit_id=p.unit_id,
        topic_id=p.topic_id,
        passage_index=p.passage_index,
        locator_type=p.locator_type,
        locator_number=p.locator_number,
        locator_label=p.locator_label,
        heading=p.heading,
        content=p.content,
        speaker_notes=p.speaker_notes,
        has_non_text_content=p.has_non_text_content,
        non_text_note=p.non_text_note,
        char_count=p.char_count,
        estimated_tokens=p.estimated_tokens,
    )


@router.get("/subjects/{subject_id}/study-materials", response_model=List[StudyMaterialRead])
def list_study_materials(
    subject_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    materials = StudyMaterialService.list_materials(session, subject_id, student.id)
    return [_to_material_read(m) for m in materials]


@router.post(
    "/subjects/{subject_id}/study-materials",
    response_model=StudyMaterialBatchUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_study_materials(
    subject_id: int,
    files: List[UploadFile] = File(...),
    title: Optional[str] = Form(default=None),
    resource_type: str = Form(default="lecture_slides"),
    unit_id: Optional[int] = Form(default=None),
    topic_id: Optional[int] = Form(default=None),
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please select at least one file to upload.")

    uploaded: List[StudyMaterialRead] = []
    errors: List[StudyMaterialBatchUploadError] = []
    single_mode = len(files) == 1

    for idx, f in enumerate(files):
        raw = await f.read()
        fname = f.filename or f"document_{idx + 1}"
        try:
            mat = StudyMaterialService.upload_and_ingest(
                session=session,
                subject_id=subject_id,
                student_id=student.id,
                filename=fname,
                file_bytes=raw,
                title=title if single_mode else None,
                resource_type=resource_type,
                unit_id=unit_id,
                topic_id=topic_id,
            )
            uploaded.append(_to_material_read(mat))
        except HTTPException as exc:
            if single_mode:
                raise
            errors.append(StudyMaterialBatchUploadError(filename=fname, detail=str(exc.detail)))

    return StudyMaterialBatchUploadResponse(uploaded=uploaded, errors=errors)


@router.get("/study-materials/{material_id}", response_model=StudyMaterialRead)
def get_study_material(
    material_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return _to_material_read(StudyMaterialService.get_material(session, material_id, student.id))


@router.get("/study-materials/{material_id}/passages", response_model=List[StudyMaterialPassageRead])
def get_study_material_passages(
    material_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    passages = StudyMaterialService.get_material_passages(session, material_id, student.id)
    return [_to_passage_read(p) for p in passages]


@router.get("/study-materials/{material_id}/file")
def download_study_material_file(
    material_id: int,
    download: bool = Query(default=False),
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    mat = StudyMaterialService.get_material(session, material_id, student.id)
    raw = get_storage().get_file(mat.storage_path)
    if raw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original file not found on disk.")
    disposition = "attachment" if download else "inline"
    return Response(
        content=raw,
        media_type=mat.mime_type,
        headers={"Content-Disposition": f'{disposition}; filename="{mat.original_filename}"'},
    )


@router.get("/study-materials/{material_id}/pages/{page_number}/visuals")
def list_study_material_page_visuals(
    material_id: int,
    page_number: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    mat = StudyMaterialService.get_material(session, material_id, student.id)
    if mat.file_ext != ".pdf":
        return {"material_id": mat.id, "page_number": page_number, "images": []}
    raw = get_storage().get_file(mat.storage_path)
    if raw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original file not found on disk.")
    imgs = extract_pdf_page_images(raw, page_number)
    return {
        "material_id": mat.id,
        "page_number": page_number,
        "images": [
            {
                "index": im["index"],
                "name": im["name"],
                "mime_type": im["mime_type"],
                "url": f"/study-materials/{mat.id}/pages/{page_number}/visuals/{im['index']}",
            }
            for im in imgs
        ],
    }


@router.get("/study-materials/{material_id}/pages/{page_number}/visuals/{image_index}")
def get_study_material_page_visual(
    material_id: int,
    page_number: int,
    image_index: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    mat = StudyMaterialService.get_material(session, material_id, student.id)
    if mat.file_ext != ".pdf":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visual extraction is only supported for PDF pages.")
    raw = get_storage().get_file(mat.storage_path)
    if raw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Original file not found on disk.")
    imgs = extract_pdf_page_images(raw, page_number)
    match = next((im for im in imgs if im["index"] == image_index), None)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Visual not found on this page.")
    return Response(content=match["data"], media_type=match["mime_type"])


@router.patch("/study-materials/{material_id}", response_model=StudyMaterialRead)
def update_study_material(
    material_id: int,
    payload: StudyMaterialUpdateRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    mat = StudyMaterialService.update_material(
        session=session,
        material_id=material_id,
        student_id=student.id,
        title=payload.title,
        resource_type=payload.resource_type,
        unit_id=payload.unit_id,
        topic_id=payload.topic_id,
        clear_unit=payload.clear_unit,
        clear_topic=payload.clear_topic,
    )
    return _to_material_read(mat)


@router.post("/study-materials/{material_id}/reindex", response_model=StudyMaterialRead)
def reindex_study_material(
    material_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    return _to_material_read(StudyMaterialService.reindex_material(session, material_id, student.id))


@router.delete("/study-materials/{material_id}", status_code=status.HTTP_200_OK)
def delete_study_material(
    material_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    StudyMaterialService.delete_material(session, material_id, student.id)
    return {"ok": True}


@router.post("/subjects/{subject_id}/study-materials/search", response_model=StudyMaterialSearchResponse)
def search_study_materials(
    subject_id: int,
    payload: StudyMaterialSearchRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student),
):
    res = StudyMaterialService.retrieve_passages(
        session=session,
        subject_id=subject_id,
        student_id=student.id,
        query=payload.query,
        material_ids=payload.material_ids,
        unit_id=payload.unit_id,
        topic_id=payload.topic_id,
        strict_unit_filter=payload.strict_unit_filter,
        limit=payload.limit,
        max_context_tokens=payload.max_context_tokens,
    )
    return StudyMaterialSearchResponse(**res)
