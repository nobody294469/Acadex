"""Encrypted Bring-Your-Own-Key (BYOK) credential service for Acadex Hosted Beta."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.config import settings
from app.models.hosted import StudentAICredential

ALLOWED_BYOK_PROVIDERS = {"gemini", "groq", "openrouter"}


def _get_fernet() -> Fernet:
    raw = (settings.CREDENTIAL_ENCRYPTION_KEY or "").strip()
    if not raw:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CREDENTIAL_ENCRYPTION_KEY is not configured on this server.",
        )
    try:
        return Fernet(raw.encode("utf-8"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CREDENTIAL_ENCRYPTION_KEY is invalid (must be a 32-byte url-safe base64 Fernet key).",
        )


def save_student_credential(
    session: Session,
    student_id: int,
    provider_id: str,
    api_key: str,
) -> dict:
    if not settings.HOSTED_BYOK_ENABLED:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="BYOK credentials are disabled.")
    pid = provider_id.strip().lower()
    if pid not in ALLOWED_BYOK_PROVIDERS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported provider '{provider_id}'. Allowed: {sorted(ALLOWED_BYOK_PROVIDERS)}.",
        )
    clean_key = (api_key or "").strip()
    if len(clean_key) < 12:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="API key appears too short.")

    fernet = _get_fernet()
    encrypted = fernet.encrypt(clean_key.encode("utf-8")).decode("utf-8")
    hint = f"...{clean_key[-4:]}"
    now = datetime.now(timezone.utc)

    existing = session.exec(
        select(StudentAICredential).where(
            StudentAICredential.student_id == student_id,
            StudentAICredential.provider_id == pid,
        )
    ).first()
    if existing:
        existing.encrypted_api_key = encrypted
        existing.key_hint = hint
        existing.is_active = True
        existing.updated_at = now
        session.add(existing)
        session.commit()
        session.refresh(existing)
        rec = existing
    else:
        rec = StudentAICredential(
            student_id=student_id,
            provider_id=pid,
            encrypted_api_key=encrypted,
            key_hint=hint,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        session.add(rec)
        session.commit()
        session.refresh(rec)

    return {
        "provider_id": rec.provider_id,
        "key_hint": rec.key_hint,
        "is_active": rec.is_active,
        "updated_at": rec.updated_at,
    }


def list_student_credentials(session: Session, student_id: int) -> List[dict]:
    rows = session.exec(
        select(StudentAICredential).where(StudentAICredential.student_id == student_id)
    ).all()
    return [
        {
            "provider_id": r.provider_id,
            "key_hint": r.key_hint,
            "is_active": r.is_active,
            "updated_at": r.updated_at,
        }
        for r in rows
    ]


def delete_student_credential(session: Session, student_id: int, provider_id: str) -> None:
    pid = provider_id.strip().lower()
    row = session.exec(
        select(StudentAICredential).where(
            StudentAICredential.student_id == student_id,
            StudentAICredential.provider_id == pid,
        )
    ).first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Credential not found.")
    session.delete(row)
    session.commit()


def get_student_byok_map(session: Session, student_id: int) -> Dict[str, str]:
    """Returns decrypted active BYOK keys strictly in-memory for server-side dispatch."""
    if not settings.HOSTED_BYOK_ENABLED:
        return {}
    rows = session.exec(
        select(StudentAICredential).where(
            StudentAICredential.student_id == student_id,
            StudentAICredential.is_active == True,
        )
    ).all()
    if not rows:
        return {}
    fernet = _get_fernet()
    out: Dict[str, str] = {}
    for r in rows:
        try:
            out[r.provider_id] = fernet.decrypt(r.encrypted_api_key.encode("utf-8")).decode("utf-8")
        except InvalidToken:
            continue
    return out
