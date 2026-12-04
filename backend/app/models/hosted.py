from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class InviteCode(SQLModel, table=True):
    __tablename__ = "invite_codes"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True, nullable=False, max_length=64)
    created_by_student_id: Optional[int] = Field(default=None, foreign_key="students.id", nullable=True)
    max_uses: int = Field(default=1, nullable=False)
    uses_count: int = Field(default=0, nullable=False)
    expires_at: Optional[datetime] = Field(default=None)
    is_revoked: bool = Field(default=False, nullable=False)
    note: Optional[str] = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StudentAICredential(SQLModel, table=True):
    __tablename__ = "student_ai_credentials"
    __table_args__ = (
        UniqueConstraint("student_id", "provider_id", name="uq_student_provider_credential"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    provider_id: str = Field(nullable=False, max_length=32, index=True)
    encrypted_api_key: str = Field(nullable=False)
    key_hint: str = Field(nullable=False, max_length=16)
    is_active: bool = Field(default=True, nullable=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class HostedRuntimeConfig(SQLModel, table=True):
    __tablename__ = "hosted_runtime_config"

    id: Optional[int] = Field(default=1, primary_key=True)
    registration_enabled: bool = Field(default=True, nullable=False)
    shared_ai_enabled: bool = Field(default=False, nullable=False)
    uploads_enabled: bool = Field(default=True, nullable=False)
    emergency_disable_reason: Optional[str] = Field(default=None, max_length=500)
    updated_by_student_id: Optional[int] = Field(default=None, foreign_key="students.id", nullable=True)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class AdminAuditLog(SQLModel, table=True):
    __tablename__ = "admin_audit_logs"

    id: Optional[int] = Field(default=None, primary_key=True)
    admin_student_id: int = Field(foreign_key="students.id", nullable=False, index=True)
    action: str = Field(nullable=False, max_length=80, index=True)
    target_type: Optional[str] = Field(default=None, max_length=50)
    target_id: Optional[str] = Field(default=None, max_length=80)
    detail: Optional[str] = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc), index=True)
