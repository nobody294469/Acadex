"""Minimal protected administration endpoints for Acadex Hosted Beta."""

import secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import get_session
from app.models.ai_usage import AIOperation
from app.models.hosted import AdminAuditLog, HostedRuntimeConfig, InviteCode
from app.models.student import Student
from app.models.study_material import StudyMaterial
from app.services.auth_service import get_current_student

router = APIRouter(prefix="/admin", tags=["Administration"])


def require_admin(current_student: Student = Depends(get_current_student)) -> Student:
    if not current_student.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return current_student


def _audit(
    session: Session,
    admin_id: int,
    action: str,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    detail: Optional[str] = None,
) -> None:
    session.add(
        AdminAuditLog(
            admin_student_id=admin_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            detail=detail[:500] if detail else None,
            created_at=datetime.now(timezone.utc),
        )
    )


def _get_or_init_runtime_config(session: Session) -> HostedRuntimeConfig:
    rt = session.get(HostedRuntimeConfig, 1)
    if rt:
        return rt
    rt = HostedRuntimeConfig(
        id=1,
        registration_enabled=settings.HOSTED_REGISTRATION_ENABLED,
        shared_ai_enabled=settings.HOSTED_SHARED_AI_ENABLED,
        uploads_enabled=True,
        updated_at=datetime.now(timezone.utc),
    )
    session.add(rt)
    session.commit()
    session.refresh(rt)
    return rt


class InviteCreateRequest(BaseModel):
    code: Optional[str] = Field(default=None, max_length=64)
    max_uses: int = Field(default=1, ge=1, le=500)
    expires_in_days: Optional[int] = Field(default=14, ge=1, le=365)
    note: Optional[str] = Field(default=None, max_length=255)


class RuntimeConfigUpdateRequest(BaseModel):
    registration_enabled: Optional[bool] = None
    shared_ai_enabled: Optional[bool] = None
    uploads_enabled: Optional[bool] = None
    emergency_disable_reason: Optional[str] = Field(default=None, max_length=500)


class SuspendUserRequest(BaseModel):
    reason: Optional[str] = Field(default="Suspended by administrator.", max_length=300)


@router.get("/overview")
def get_admin_overview(
    session: Session = Depends(get_session),
    admin: Student = Depends(require_admin),
):
    students = session.exec(select(Student)).all()
    materials = session.exec(select(StudyMaterial)).all()
    total_storage_bytes = sum(m.file_size_bytes for m in materials)

    cutoff_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    recent_ops = session.exec(
        select(AIOperation).where(AIOperation.created_at >= cutoff_24h)
    ).all()
    failed_ops = [
        {
            "operation_id": op.operation_id,
            "task_category": op.task_category,
            "status": op.status,
            "error_message": (op.error_message or "")[:200],
            "created_at": op.created_at,
        }
        for op in sorted(recent_ops, key=lambda o: o.created_at, reverse=True)
        if op.status == "failed"
    ][:10]

    rt = _get_or_init_runtime_config(session)
    return {
        "total_students": len(students),
        "suspended_students": sum(1 for s in students if s.is_suspended),
        "total_storage_bytes": total_storage_bytes,
        "max_global_storage_bytes": settings.HOSTED_MAX_GLOBAL_STORAGE_BYTES,
        "ai_ops_last_24h": len(recent_ops),
        "ai_tokens_last_24h": sum(op.total_tokens for op in recent_ops),
        "recent_failed_ops": failed_ops,
        "runtime_config": {
            "registration_enabled": rt.registration_enabled,
            "shared_ai_enabled": rt.shared_ai_enabled,
            "uploads_enabled": rt.uploads_enabled,
            "emergency_disable_reason": rt.emergency_disable_reason,
            "updated_at": rt.updated_at,
        },
        "users": [
            {
                "id": s.id,
                "email": s.email,
                "full_name": s.full_name,
                "is_admin": s.is_admin,
                "is_suspended": s.is_suspended,
                "age_verified_18_plus": s.age_verified_18_plus,
                "created_at": s.created_at,
            }
            for s in students
        ],
    }


@router.get("/invites")
def list_invites(
    session: Session = Depends(get_session),
    admin: Student = Depends(require_admin),
):
    rows = session.exec(select(InviteCode).order_by(InviteCode.created_at.desc())).all()
    return [
        {
            "id": r.id,
            "code": r.code,
            "max_uses": r.max_uses,
            "uses_count": r.uses_count,
            "expires_at": r.expires_at,
            "is_revoked": r.is_revoked,
            "note": r.note,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/invites", status_code=status.HTTP_201_CREATED)
def create_invite(
    req: InviteCreateRequest,
    session: Session = Depends(get_session),
    admin: Student = Depends(require_admin),
):
    code = (req.code or f"ACX-{secrets.token_urlsafe(6).upper()}").strip()
    existing = session.exec(select(InviteCode).where(InviteCode.code == code)).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Invite code already exists.")

    exp = datetime.now(timezone.utc) + timedelta(days=req.expires_in_days) if req.expires_in_days else None
    inv = InviteCode(
        code=code,
        created_by_student_id=admin.id,
        max_uses=req.max_uses,
        expires_at=exp,
        note=req.note,
        created_at=datetime.now(timezone.utc),
    )
    session.add(inv)
    _audit(session, admin.id, "create_invite", "invite_code", code, f"max_uses={req.max_uses}")
    session.commit()
    session.refresh(inv)
    return {
        "id": inv.id,
        "code": inv.code,
        "max_uses": inv.max_uses,
        "uses_count": inv.uses_count,
        "expires_at": inv.expires_at,
        "is_revoked": inv.is_revoked,
        "note": inv.note,
    }


@router.delete("/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invite(
    invite_id: int,
    session: Session = Depends(get_session),
    admin: Student = Depends(require_admin),
):
    inv = session.get(InviteCode, invite_id)
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite code not found.")
    inv.is_revoked = True
    session.add(inv)
    _audit(session, admin.id, "revoke_invite", "invite_code", inv.code)
    session.commit()
    return None


@router.patch("/runtime-config")
def update_runtime_config(
    req: RuntimeConfigUpdateRequest,
    session: Session = Depends(get_session),
    admin: Student = Depends(require_admin),
):
    rt = _get_or_init_runtime_config(session)
    if req.registration_enabled is not None:
        rt.registration_enabled = req.registration_enabled
    if req.shared_ai_enabled is not None:
        rt.shared_ai_enabled = req.shared_ai_enabled
    if req.uploads_enabled is not None:
        rt.uploads_enabled = req.uploads_enabled
    if req.emergency_disable_reason is not None:
        rt.emergency_disable_reason = req.emergency_disable_reason.strip() or None
    rt.updated_by_student_id = admin.id
    rt.updated_at = datetime.now(timezone.utc)
    session.add(rt)
    _audit(
        session,
        admin.id,
        "update_runtime_config",
        "hosted_runtime_config",
        "1",
        f"reg={rt.registration_enabled},shared_ai={rt.shared_ai_enabled},uploads={rt.uploads_enabled}",
    )
    session.commit()
    session.refresh(rt)
    return {
        "registration_enabled": rt.registration_enabled,
        "shared_ai_enabled": rt.shared_ai_enabled,
        "uploads_enabled": rt.uploads_enabled,
        "emergency_disable_reason": rt.emergency_disable_reason,
        "updated_at": rt.updated_at,
    }


@router.post("/users/{student_id}/suspend")
def suspend_user(
    student_id: int,
    req: SuspendUserRequest,
    session: Session = Depends(get_session),
    admin: Student = Depends(require_admin),
):
    target = session.get(Student, student_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    if target.id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot suspend your own admin account.")
    target.is_suspended = True
    target.suspended_reason = req.reason
    session.add(target)
    _audit(session, admin.id, "suspend_user", "student", str(student_id), req.reason)
    session.commit()
    return {"id": target.id, "is_suspended": True}


@router.post("/users/{student_id}/unsuspend")
def unsuspend_user(
    student_id: int,
    session: Session = Depends(get_session),
    admin: Student = Depends(require_admin),
):
    target = session.get(Student, student_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    target.is_suspended = False
    target.suspended_reason = None
    session.add(target)
    _audit(session, admin.id, "unsuspend_user", "student", str(student_id))
    session.commit()
    return {"id": target.id, "is_suspended": False}
