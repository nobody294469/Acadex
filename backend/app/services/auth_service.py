from datetime import datetime, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import get_session
from app.core.security import hash_password, verify_password, decode_access_token
from app.models.hosted import HostedRuntimeConfig, InviteCode, StudentAICredential
from app.models.student import Student
from app.schemas.auth import StudentRegister, StudentLogin

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_student_by_email(session: Session, email: str) -> Student | None:
    statement = select(Student).where(Student.email == email.lower().strip())
    return session.exec(statement).first()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def register_student(session: Session, student_in: StudentRegister) -> Student:
    is_hosted = (settings.DEPLOYMENT_MODE or "personal_local").strip().lower() == "hosted_beta"

    if is_hosted:
        rt = session.get(HostedRuntimeConfig, 1)
        reg_enabled = rt.registration_enabled if rt is not None else settings.HOSTED_REGISTRATION_ENABLED
        if not reg_enabled:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="New student registration is currently closed by the administrator.",
            )
        if settings.HOSTED_REQUIRE_AGE_18_PLUS and not student_in.age_confirmed_18_plus:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You must confirm that you are 18 years of age or older to register.",
            )

    normalized_email = student_in.email.lower().strip()
    existing = get_student_by_email(session, normalized_email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A student with this email address already exists.",
        )

    matched_invite: InviteCode | None = None
    clean_code = (student_in.invite_code or "").strip()
    if is_hosted and settings.HOSTED_INVITE_ONLY:
        if not clean_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="An invitation code is required to register for Acadex Beta.",
            )
        matched_invite = session.exec(
            select(InviteCode).where(InviteCode.code == clean_code)
        ).first()
        now_utc = datetime.now(timezone.utc)
        exp = _as_utc(matched_invite.expires_at) if matched_invite else None
        if (
            not matched_invite
            or matched_invite.is_revoked
            or (exp is not None and exp <= now_utc)
            or matched_invite.uses_count >= matched_invite.max_uses
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid, expired, or exhausted invitation code.",
            )

    student = Student(
        email=normalized_email,
        full_name=student_in.full_name.strip(),
        hashed_password=hash_password(student_in.password),
        age_verified_18_plus=bool(student_in.age_confirmed_18_plus),
        invited_by_code=matched_invite.code if matched_invite else (clean_code or None),
    )
    session.add(student)
    if matched_invite:
        matched_invite.uses_count += 1
        session.add(matched_invite)
    session.commit()
    session.refresh(student)
    return student


def authenticate_student(session: Session, login_in: StudentLogin) -> Student | None:
    student = get_student_by_email(session, login_in.email)
    if not student:
        return None
    if not verify_password(login_in.password, student.hashed_password):
        return None
    if student.is_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=student.suspended_reason or "This account has been suspended by an administrator.",
        )
    return student


def get_current_student(
    token: str = Depends(oauth2_scheme),
    session: Session = Depends(get_session),
) -> Student:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate authentication credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_access_token(token)
    if payload is None:
        raise credentials_exception

    student_id_str = payload.get("sub")
    if student_id_str is None:
        raise credentials_exception

    try:
        student_id = int(student_id_str)
    except ValueError:
        raise credentials_exception

    student = session.get(Student, student_id)
    if student is None:
        raise credentials_exception
    if student.is_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=student.suspended_reason or "This account has been suspended by an administrator.",
        )

    return student


def delete_student_account(session: Session, student_id: int) -> None:
    """Permanently deletes a student account, all owned courses, files, credentials, and activity."""
    from app.models.ai_usage import AIOperation, AIProviderCall, AIQuotaReservation
    from app.models.hosted import AdminAuditLog, HostedRuntimeConfig
    from app.models.progress import StudentActivity
    from app.models.subject import Subject
    from app.services.storage import get_storage
    from app.services.subject_service import delete_subject

    student = session.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    # 1. Delete all owned subjects (handles units, topics, learn, notes, tests, mistakes, study materials, assistant)
    subject_ids = [
        s.id for s in session.exec(select(Subject).where(Subject.student_id == student_id)).all() if s.id is not None
    ]
    for sid in subject_ids:
        delete_subject(session, sid, student_id)

    # 2. Delete stored credentials, activities, AI usage records, and storage prefix
    for cred in session.exec(select(StudentAICredential).where(StudentAICredential.student_id == student_id)).all():
        session.delete(cred)
    for act in session.exec(select(StudentActivity).where(StudentActivity.student_id == student_id)).all():
        session.delete(act)
    for res in session.exec(select(AIQuotaReservation).where(AIQuotaReservation.student_id == student_id)).all():
        session.delete(res)
    # Anonymize AI usage records instead of deleting so global & provider-level quota accounting stay accurate
    ops = session.exec(select(AIOperation).where(AIOperation.student_id == student_id)).all()
    for op in ops:
        op.student_id = None
        op.subject_id = None
        op.final_outcome = None
        op.idempotency_key = None
        op.error_message = None
        session.add(op)

    # Detach invite/admin references if any
    for inv in session.exec(select(InviteCode).where(InviteCode.created_by_student_id == student_id)).all():
        inv.created_by_student_id = None
        session.add(inv)
    for log in session.exec(select(AdminAuditLog).where(AdminAuditLog.admin_student_id == student_id)).all():
        session.delete(log)
    rt = session.get(HostedRuntimeConfig, 1)
    if rt and rt.updated_by_student_id == student_id:
        rt.updated_by_student_id = None
        session.add(rt)

    try:
        get_storage().delete_student_directory(student_id)
    except Exception:
        pass

    session.delete(student)
    session.commit()
