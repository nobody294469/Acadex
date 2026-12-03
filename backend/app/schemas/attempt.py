from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict
from pydantic import BaseModel, ConfigDict


class AttemptStatus(str, Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    PAUSED = "paused"
    SUBMITTED = "submitted"
    AUTO_SUBMITTED = "auto_submitted"


class ExamQuestionRead(BaseModel):
    """
    Exam-safe question payload sent to the student during an active exam attempt.
    CRITICAL: Never includes correct_answer, reference_answer, explanation, solution_steps, or rubric.
    """
    id: int
    slot_index: int
    question_type: str
    difficulty: str
    marks: int
    question_text: str
    options: Optional[List[str]] = None

    model_config = ConfigDict(from_attributes=True)


class AttemptAnswerSaveRequest(BaseModel):
    answer_text: Optional[str] = None


class AttemptAnswerRead(BaseModel):
    question_id: int
    answer_text: Optional[str] = None
    saved_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExamAttemptTiming(BaseModel):
    server_now: datetime
    status: str
    started_at: datetime
    paused_at: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    time_limit_seconds: int
    accumulated_paused_seconds: int
    remaining_seconds: int


class ExamAttemptDetail(BaseModel):
    id: int
    test_id: int
    test_title: str
    student_id: int
    status: str
    timing: ExamAttemptTiming
    total_questions: int
    answered_count: int
    questions: List[ExamQuestionRead]
    answers: Dict[int, Optional[str]]

    model_config = ConfigDict(from_attributes=True)


class ExamAttemptStatusResponse(BaseModel):
    id: int
    test_id: int
    status: str
    timing: ExamAttemptTiming
    total_questions: int
    answered_count: int

    model_config = ConfigDict(from_attributes=True)


class ExamSubmissionResponse(BaseModel):
    attempt_id: int
    test_id: int
    status: str
    submitted_at: datetime
    total_questions: int
    answered_questions: int
    message: str
