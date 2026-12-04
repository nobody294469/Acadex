"""API router for AI usage monitoring, operation logs, and provider health.
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session

from pydantic import BaseModel, Field
from app.core.database import get_session
from app.models.student import Student
from app.services.auth_service import get_current_student
from app.services.byok_service import (
    delete_student_credential,
    list_student_credentials,
    save_student_credential,
)
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.model_registry import ModelRegistry
from app.schemas.ai import (
    AIUsageSummaryResponse,
    AIOperationsListResponse,
    AIOperationListItem,
)

router = APIRouter(prefix="/ai", tags=["AI Operations & Usage"])


@router.get("/usage/summary", response_model=AIUsageSummaryResponse)
def get_ai_usage_summary(
    current_student: Student = Depends(get_current_student),
    session: Session = Depends(get_session)
):
    """Returns the authenticated student's current AI usage metrics, remaining quotas,
    next reset timestamp, and active provider health status.
    """
    summary_data = AIQuotaManager.get_student_usage_summary(session, current_student.id)
    return AIUsageSummaryResponse.model_validate(summary_data)


@router.get("/operations", response_model=AIOperationsListResponse)
def get_ai_operations_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    task: Optional[str] = Query(default=None),
    current_student: Student = Depends(get_current_student),
    session: Session = Depends(get_session)
):
    """Returns paginated history of AI operations executed for the student, including
    latency, token counts, model provenance, and status.
    """
    total, items = AIQuotaManager.get_student_operations(
        session=session,
        student_id=current_student.id,
        limit=limit,
        offset=offset,
        task=task
    )

    list_items = [
        AIOperationListItem(
            operation_id=op.operation_id,
            task=op.task_category,
            status=op.status,
            provider=getattr(op, "provider_id", "mock" if op.execution_mode == "mock" else "gemini"),
            model=getattr(op, "model_id", "mock-academic-engine" if op.execution_mode == "mock" else None),
            total_tokens=op.total_tokens,
            latency_ms=op.total_latency_ms,
            provenance="mock" if op.execution_mode == "mock" else "ai_live",
            error_category=op.error_message,
            created_at=op.created_at
        )
        for op in items
    ]

    return AIOperationsListResponse(total=total, items=list_items)


@router.get("/models")
def get_registered_models(
    current_student: Student = Depends(get_current_student)
):
    """Returns registered models and their qualification statuses (read-only audit)."""
    models = ModelRegistry.list_all()
    return [
        {
            "model_id": m.model_id,
            "provider_id": m.provider_id,
            "display_name": m.display_name,
            "enabled": m.enabled,
            "qualification_status": m.qualification_status.value,
            "published_free_tier": m.published_free_tier,
            "allowed_tasks": [t.value for t in m.allowed_task_categories]
        }
        for m in models
    ]


class BYOKCredentialUpsert(BaseModel):
    api_key: str = Field(min_length=12, max_length=300)


@router.get("/credentials")
def get_my_ai_credentials(
    current_student: Student = Depends(get_current_student),
    session: Session = Depends(get_session),
):
    """Returns masked hints for the student's stored BYOK credentials (never plaintext keys)."""
    return list_student_credentials(session, current_student.id)


@router.put("/credentials/{provider_id}")
def upsert_my_ai_credential(
    provider_id: str,
    req: BYOKCredentialUpsert,
    current_student: Student = Depends(get_current_student),
    session: Session = Depends(get_session),
):
    return save_student_credential(session, current_student.id, provider_id, req.api_key)


@router.delete("/credentials/{provider_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_ai_credential(
    provider_id: str,
    current_student: Student = Depends(get_current_student),
    session: Session = Depends(get_session),
):
    delete_student_credential(session, current_student.id, provider_id)
    return None
