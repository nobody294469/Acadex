from typing import List
from fastapi import APIRouter, Depends, status
from sqlmodel import Session

from app.core.database import get_session
from app.models.student import Student
from app.schemas.assistant import (
    AssistantAskRequest,
    AssistantConversationCreate,
    AssistantConversationDetailRead,
    AssistantConversationRead,
    AssistantConversationUpdate,
    AssistantMessageRead,
)
from app.services.assistant_service import AssistantService
from app.services.auth_service import get_current_student

router = APIRouter(tags=["Academic Assistant"])


@router.get(
    "/subjects/{subject_id}/assistant/conversations",
    response_model=List[AssistantConversationRead],
)
def list_conversations(
    subject_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return AssistantService.list_conversations(session, subject_id, current_student.id)


@router.post(
    "/subjects/{subject_id}/assistant/conversations",
    response_model=AssistantConversationRead,
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    subject_id: int,
    req: AssistantConversationCreate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return AssistantService.create_conversation(session, subject_id, current_student, req)


@router.get(
    "/assistant/conversations/{conversation_id}",
    response_model=AssistantConversationDetailRead,
)
def get_conversation_detail(
    conversation_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return AssistantService.get_conversation_detail(session, conversation_id, current_student.id)


@router.patch(
    "/assistant/conversations/{conversation_id}",
    response_model=AssistantConversationRead,
)
def update_conversation(
    conversation_id: int,
    req: AssistantConversationUpdate,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return AssistantService.update_conversation(session, conversation_id, current_student.id, req)


@router.delete(
    "/assistant/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_conversation(
    conversation_id: int,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    AssistantService.delete_conversation(session, conversation_id, current_student.id)
    return None


@router.post(
    "/assistant/conversations/{conversation_id}/messages",
    response_model=AssistantMessageRead,
)
async def ask_message(
    conversation_id: int,
    req: AssistantAskRequest,
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    return await AssistantService.ask_message(
        session=session,
        conversation_id=conversation_id,
        student=current_student,
        message_text=req.message,
        grounding_mode=req.grounding_mode,
        selected_material_ids=req.selected_material_ids,
        unit_id=req.unit_id,
        topic_id=req.topic_id,
        target_material_id=req.target_material_id,
        target_locator_number=req.target_locator_number,
        include_visual_analysis=req.include_visual_analysis,
    )
