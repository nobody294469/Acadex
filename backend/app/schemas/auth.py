from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, ConfigDict


class StudentRegister(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=100)
    invite_code: Optional[str] = Field(default=None, max_length=64)
    age_confirmed_18_plus: bool = False


class StudentLogin(BaseModel):
    email: EmailStr
    password: str


class StudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str
    is_admin: bool = False
    is_suspended: bool = False
    age_verified_18_plus: bool = False
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    student: StudentRead
