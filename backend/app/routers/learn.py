from typing import List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session

from app.core.database import get_session
from app.services.auth_service import get_current_student
from app.models.student import Student
from app.schemas.learn import (
    TopicExplanationRequest,
    FollowUpRequest,
    FollowUpResponse,
    LearningSessionDetailRead,
    LearningMessageRead,
    UnderstandingCheckQuestionRead,
    UnderstandingCheckAnswerRequest
)
from app.services.learning_service import LearningService

router = APIRouter(prefix="/topics/{topic_id}/learn", tags=["learn"])


@router.get("", response_model=LearningSessionDetailRead)
def get_topic_learn_session(
    topic_id: int,
    mode: Optional[str] = Query(default=None, description="Optional explanation mode to retrieve"),
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Retrieves current learning session, history, and understanding checks for a syllabus topic."""
    return LearningService.get_session_detail(session, topic_id, student.id, mode=mode)


@router.post("/explain", response_model=LearningSessionDetailRead)
async def explain_topic(
    topic_id: int,
    request: TopicExplanationRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Generates an academic explanation for a confirmed topic across 6 modes or 'Explain Differently'."""
    return await LearningService.explain_topic(session, topic_id, student, request)


@router.post("/follow-up", response_model=LearningMessageRead)
async def ask_topic_follow_up(
    topic_id: int,
    request: FollowUpRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Asks a contextual follow-up question strictly scoped to the selected topic."""
    return await LearningService.ask_follow_up(session, topic_id, student, request)


@router.post("/checks/generate", response_model=List[UnderstandingCheckQuestionRead])
async def generate_understanding_checks(
    topic_id: int,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Generates a lightweight 2-3 question understanding check for the selected topic."""
    return await LearningService.generate_understanding_check(session, topic_id, student)


@router.post("/checks/{check_id}/answer", response_model=UnderstandingCheckQuestionRead)
def answer_understanding_check(
    topic_id: int,
    check_id: int,
    request: UnderstandingCheckAnswerRequest,
    session: Session = Depends(get_session),
    student: Student = Depends(get_current_student)
):
    """Submits an answer to a topic understanding check and receives immediate feedback and evaluation."""
    return LearningService.answer_understanding_check(session, topic_id, check_id, student, request)
