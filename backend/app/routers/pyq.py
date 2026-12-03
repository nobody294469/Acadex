from typing import List, Optional
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlmodel import Session

from app.core.database import get_session
from app.models.student import Student
from app.schemas.pyq import (
    PYQAnalyticsResponse,
    PYQAnswerRequest,
    PYQAnswerUpdateRequest,
    PYQBulkAnswerExecuteResponse,
    PYQBulkAnswerPlanResponse,
    PYQBulkAnswerRequest,
    PYQMappingUpdate,
    PYQMergeRequest,
    PYQPaperCreateText,
    PYQPaperDetail,
    PYQPaperSummary,
    PYQPaperUpdateMeta,
    PYQPracticeGenerateRequest,
    PYQQuestionBankResponse,
    PYQQuestionCreate,
    PYQQuestionRead,
    PYQQuestionUpdate,
    PYQRecommendationItem,
    PYQSplitRequest,
)
from app.services.auth_service import get_current_student
from app.services.pyq_analytics_service import PYQAnalyticsService
from app.services.pyq_service import PYQService

router = APIRouter(prefix="/pyqs", tags=["PYQ Intelligence"])


@router.post("/papers/upload", response_model=PYQPaperDetail)
async def upload_pyq_paper(
    subject_id: int = Form(...),
    title: str = Form(...),
    resource_type: str = Form(default="previous_year_paper"),
    source_description: Optional[str] = Form(default=None),
    teacher_or_source: Optional[str] = Form(default=None),
    exam_year: Optional[int] = Form(default=None),
    semester: Optional[str] = Form(default=None),
    exam_session: Optional[str] = Form(default=None),
    institution: Optional[str] = Form(default=None),
    course_branch: Optional[str] = Form(default=None),
    subject_code: Optional[str] = Form(default=None),
    use_ai: bool = Form(default=False),
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    content = await file.read()
    meta = {
        "resource_type": resource_type,
        "source_description": source_description,
        "teacher_or_source": teacher_or_source,
        "exam_year": exam_year,
        "semester": semester,
        "exam_session": exam_session,
        "institution": institution,
        "course_branch": course_branch,
        "subject_code": subject_code,
    }
    return await PYQService.upload_paper_file(
        session=session,
        student_id=current_student.id,
        subject_id=subject_id,
        title=title,
        filename=file.filename or "paper.pdf",
        content=content,
        meta=meta,
        use_ai=use_ai,
    )


@router.post("/papers/text", response_model=PYQPaperDetail)
async def create_pyq_paper_from_text(
    payload: PYQPaperCreateText,
    use_ai: bool = Query(default=False),
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return await PYQService.create_paper_from_text(
        session=session,
        student_id=current_student.id,
        req=payload,
        use_ai=use_ai,
    )


@router.get("/subject/{subject_id}/papers", response_model=List[PYQPaperSummary])
def list_subject_pyq_papers(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.list_papers(session=session, subject_id=subject_id, student_id=current_student.id)


@router.get("/papers/{paper_id}", response_model=PYQPaperDetail)
def get_pyq_paper_detail(
    paper_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.get_paper_detail(session=session, paper_id=paper_id, student_id=current_student.id)


@router.put("/papers/{paper_id}", response_model=PYQPaperDetail)
def update_pyq_paper_meta(
    paper_id: int,
    payload: PYQPaperUpdateMeta,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.update_paper_meta(session=session, paper_id=paper_id, student_id=current_student.id, req=payload)


@router.delete("/papers/{paper_id}")
def delete_pyq_paper(
    paper_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.delete_paper(session=session, paper_id=paper_id, student_id=current_student.id)


@router.post("/papers/{paper_id}/confirm", response_model=PYQPaperDetail)
def confirm_pyq_paper(
    paper_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.confirm_paper(session=session, paper_id=paper_id, student_id=current_student.id)


@router.put("/questions/{question_id}", response_model=PYQQuestionRead)
def update_pyq_question(
    question_id: int,
    payload: PYQQuestionUpdate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.update_question(session=session, question_id=question_id, student_id=current_student.id, req=payload)


@router.post("/questions/{question_id}/split", response_model=List[PYQQuestionRead])
def split_pyq_question(
    question_id: int,
    payload: PYQSplitRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.split_question(session=session, question_id=question_id, student_id=current_student.id, req=payload)


@router.post("/questions/{question_id}/merge", response_model=PYQQuestionRead)
def merge_pyq_questions(
    question_id: int,
    payload: PYQMergeRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.merge_questions(
        session=session,
        question_id=question_id,
        student_id=current_student.id,
        target_question_id=payload.target_question_id,
    )


@router.put("/questions/{question_id}/mappings", response_model=PYQQuestionRead)
def update_pyq_question_mappings(
    question_id: int,
    payload: PYQMappingUpdate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.update_question_mappings(session=session, question_id=question_id, student_id=current_student.id, req=payload)


@router.post("/papers/{paper_id}/questions", response_model=PYQQuestionRead)
def add_pyq_question(
    paper_id: int,
    payload: PYQQuestionCreate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.add_question(session=session, paper_id=paper_id, student_id=current_student.id, req=payload)


@router.post("/questions/{question_id}/answer", response_model=PYQQuestionRead)
async def generate_pyq_suggested_answer(
    question_id: int,
    payload: PYQAnswerRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return await PYQService.generate_suggested_answer(
        session=session,
        question_id=question_id,
        student_id=current_student.id,
        req=payload,
    )


@router.put("/questions/{question_id}/answer", response_model=PYQQuestionRead)
def update_pyq_suggested_answer(
    question_id: int,
    payload: PYQAnswerUpdateRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.update_suggested_answer(
        session=session,
        question_id=question_id,
        student_id=current_student.id,
        req=payload,
    )


@router.post("/answers/bulk-plan", response_model=PYQBulkAnswerPlanResponse)
def plan_bulk_pyq_answers(
    payload: PYQBulkAnswerRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.plan_bulk_answers(session=session, student_id=current_student.id, req=payload)


@router.post("/answers/bulk-generate", response_model=PYQBulkAnswerExecuteResponse)
async def execute_bulk_pyq_answers(
    payload: PYQBulkAnswerRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return await PYQService.execute_bulk_answers(session=session, student_id=current_student.id, req=payload)


@router.get("/subject/{subject_id}/analytics", response_model=PYQAnalyticsResponse)
def get_pyq_analytics(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQAnalyticsService.get_subject_analytics(session=session, subject_id=subject_id, student_id=current_student.id)


@router.get("/subject/{subject_id}/recommendations", response_model=List[PYQRecommendationItem])
def get_pyq_recommendations(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQAnalyticsService.get_personalized_recommendations(
        session=session, subject_id=subject_id, student_id=current_student.id
    )


@router.get("/subject/{subject_id}/bank", response_model=PYQQuestionBankResponse)
def get_pyq_question_bank(
    subject_id: int,
    resource_type: Optional[str] = Query(default=None),
    paper_id: Optional[int] = Query(default=None),
    unit_id: Optional[int] = Query(default=None),
    topic_id: Optional[int] = Query(default=None),
    exam_year: Optional[int] = Query(default=None),
    marks: Optional[float] = Query(default=None),
    question_type: Optional[str] = Query(default=None),
    mapping_status: Optional[str] = Query(default=None),
    repeated_only: bool = Query(default=False),
    is_compulsory: Optional[bool] = Query(default=None),
    has_answer: Optional[bool] = Query(default=None),
    missing_context: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.get_question_bank(
        session=session,
        subject_id=subject_id,
        student_id=current_student.id,
        resource_type=resource_type,
        paper_id=paper_id,
        unit_id=unit_id,
        topic_id=topic_id,
        exam_year=exam_year,
        marks=marks,
        question_type=question_type,
        mapping_status=mapping_status,
        repeated_only=repeated_only,
        is_compulsory=is_compulsory,
        has_answer=has_answer,
        missing_context=missing_context,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("/practice")
def create_pyq_practice_test(
    payload: PYQPracticeGenerateRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return PYQService.create_pyq_practice_test(session=session, student_id=current_student.id, req=payload)
