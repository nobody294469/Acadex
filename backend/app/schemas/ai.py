"""Pydantic schemas for AI usage monitoring, operation logs, and provider health.
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class ProviderStatusItem(BaseModel):
    provider_id: str
    status: str
    is_configured: bool
    cooldown_until: Optional[datetime] = None
    consecutive_failures: int = 0


class AIUsageSummaryResponse(BaseModel):
    execution_mode: str
    hourly_operations_used: int
    hourly_operations_limit: int
    hourly_operations_remaining: int
    daily_operations_used: int
    daily_operations_limit: int
    daily_operations_remaining: int
    daily_tokens_used: int
    daily_tokens_limit: int
    daily_tokens_remaining: int
    reset_timestamp: datetime
    providers: List[ProviderStatusItem] = Field(default_factory=list)


class AIOperationListItem(BaseModel):
    operation_id: str
    task: str
    status: str
    provider: Optional[str] = None
    model: Optional[str] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[float] = None
    provenance: str = "unknown"
    error_category: Optional[str] = None
    created_at: datetime


class AIOperationsListResponse(BaseModel):
    total: int
    items: List[AIOperationListItem]
