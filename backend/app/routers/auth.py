from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session
from app.core.database import get_session
from app.core.security import create_access_token
from app.models.student import Student
from app.schemas.auth import StudentRegister, StudentLogin, StudentRead, Token
from app.services.auth_service import (
    register_student,
    authenticate_student,
    get_current_student,
    delete_student_account,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register(
    student_in: StudentRegister,
    session: Session = Depends(get_session)
):
    student = register_student(session, student_in)
    access_token = create_access_token(data={"sub": str(student.id), "email": student.email})
    return Token(
        access_token=access_token,
        token_type="bearer",
        student=StudentRead.model_validate(student)
    )


@router.post("/login", response_model=Token)
def login(
    login_in: StudentLogin,
    session: Session = Depends(get_session)
):
    student = authenticate_student(session, login_in)
    if not student:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(data={"sub": str(student.id), "email": student.email})
    return Token(
        access_token=access_token,
        token_type="bearer",
        student=StudentRead.model_validate(student)
    )


@router.get("/me", response_model=StudentRead)
def read_current_student(
    current_student: Student = Depends(get_current_student)
):
    return StudentRead.model_validate(current_student)


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    session: Session = Depends(get_session),
    current_student: Student = Depends(get_current_student),
):
    delete_student_account(session, current_student.id)
    return None
