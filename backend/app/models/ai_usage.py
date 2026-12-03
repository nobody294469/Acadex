"""Persistent Data Models for AI Usage Accounting, Operations, and Quota Reservations.
"""

from datetime import datetime, timezone
from typing import Optional
from sqlmodel import Field, SQLModel


class AIOperation(SQLModel, table=True):
    __tablename__ = "ai_operations"

    id: Optional[int] = Field(default=None, primary_key=True)
    operation_id: str = Field(nullable=False, unique=True, index=True)
    idempotency_key: Optional[str] = Field(default=None, index=True)

    student_id: Optional[int] = Field(default=None, foreign_key="students.id", nullable=True, index=True)
    subject_id: Optional[int] = Field(default=None, foreign_key="subjects.id", nullable=True, index=True)

    task_category: str = Field(nullable=False, index=True)
    execution_mode: str = Field(nullable=False, index=True)  # live, mock, unavailable
    status: str = Field(default="in_progress", nullable=False, index=True)  # in_progress, completed, failed, rate_limited

    token_budget: int = Field(default=4096, nullable=False)
    actual_calls_count: int = Field(default=0, nullable=False)

    total_input_tokens: int = Field(default=0, nullable=False)
    total_output_tokens: int = Field(default=0, nullable=False)
    total_tokens: int = Field(default=0, nullable=False)
    unknown_tokens_count: int = Field(default=0, nullable=False)

    total_latency_ms: float = Field(default=0.0, nullable=False)
    final_outcome: Optional[str] = Field(default=None)
    error_message: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)
    completed_at: Optional[datetime] = Field(default=None)


class AIProviderCall(SQLModel, table=True):
    __tablename__ = "ai_provider_calls"

    id: Optional[int] = Field(default=None, primary_key=True)
    operation_id: str = Field(nullable=False, index=True)
    provider_id: str = Field(nullable=False, index=True)
    requested_model: str = Field(nullable=False)
    actual_model: Optional[str] = Field(default=None)

    attempt_number: int = Field(default=1, nullable=False)
    status: str = Field(default="success", nullable=False, index=True)  # success, failed, rate_limited, timeout
    error_category: Optional[str] = Field(default=None)
    retry_reason: Optional[str] = Field(default=None)

    input_tokens: Optional[int] = Field(default=None)
    output_tokens: Optional[int] = Field(default=None)
    total_tokens: Optional[int] = Field(default=None)
    latency_ms: float = Field(default=0.0, nullable=False)
    provider_request_id: Optional[str] = Field(default=None)

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)


class AIQuotaReservation(SQLModel, table=True):
    __tablename__ = "ai_quota_reservations"

    id: Optional[int] = Field(default=None, primary_key=True)
    reservation_id: str = Field(nullable=False, unique=True, index=True)
    student_id: Optional[int] = Field(default=None, index=True)
    provider_id: str = Field(nullable=False, index=True)
    model_id: str = Field(nullable=False, index=True)
    task_category: str = Field(nullable=False)

    reserved_tokens: int = Field(default=4096, nullable=False)
    status: str = Field(default="active", nullable=False, index=True)  # active, reconciled, released, expired

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime = Field(nullable=False, index=True)
    reconciled_at: Optional[datetime] = Field(default=None)
