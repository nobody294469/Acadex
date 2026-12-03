from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict


class StudentRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=6, max_length=100)


class StudentLogin(BaseModel):
    email: EmailStr
    password: str


class StudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    student: StudentRead
