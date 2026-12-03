from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session, select
from app.core.database import get_session
from app.core.security import hash_password, verify_password, decode_access_token
from app.models.student import Student
from app.schemas.auth import StudentRegister, StudentLogin

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_student_by_email(session: Session, email: str) -> Student | None:
    statement = select(Student).where(Student.email == email.lower().strip())
    return session.exec(statement).first()


def register_student(session: Session, student_in: StudentRegister) -> Student:
    normalized_email = student_in.email.lower().strip()
    existing = get_student_by_email(session, normalized_email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A student with this email address already exists."
        )

    student = Student(
        email=normalized_email,
        full_name=student_in.full_name.strip(),
        hashed_password=hash_password(student_in.password)
    )
    session.add(student)
    session.commit()
    session.refresh(student)
    return student


def authenticate_student(session: Session, login_in: StudentLogin) -> Student | None:
    student = get_student_by_email(session, login_in.email)
    if not student:
        return None
    if not verify_password(login_in.password, student.hashed_password):
        return None
    return student


def get_current_student(
    token: str = Depends(oauth2_scheme),
    session: Session = Depends(get_session)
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

    return student
