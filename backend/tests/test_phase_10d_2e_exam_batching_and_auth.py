import uuid
import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.main import _build_workflow_availability
from app.models.ai_usage import AIOperation
from app.models.student import Student
from app.models.subject import Subject
from app.models.test import Test
from app.schemas.test import QuestionType, TestDifficulty
from app.schemas.question import (
    BatchQuestionValidationItem,
    BatchQuestionValidationResult,
    BlueprintItem,
    GeneratedQuestionItem,
)
from app.services.ai.errors import AIUnavailableError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.types import AIMode, AIOperationContext, EducationalTaskCategory
from app.services.question_generator_service import MAX_BATCH_SIZE, QuestionGeneratorService
from app.services.semantic_question_validator import SemanticQuestionValidator


@pytest.fixture
def mem_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_sixty_mark_exam_batches_by_unit_and_numerical_flag():
    blueprint = []
    slot = 1
    for unit_id in range(1, 6):
        for qtype, marks in [
            (QuestionType.MCQ, 2),
            (QuestionType.SHORT_ANSWER, 4),
            (QuestionType.LONG_ANSWER, 6),
        ]:
            blueprint.append(
                BlueprintItem(
                    slot_index=slot,
                    test_id=1,
                    unit_id=unit_id,
                    unit_title=f"Unit {unit_id}",
                    question_type=qtype,
                    difficulty=TestDifficulty.MEDIUM,
                    marks=marks,
                    target_topic_id=unit_id * 10 + slot,
                    target_topic_title=f"Topic {slot}",
                )
            )
            slot += 1

    assert sum(b.marks for b in blueprint) == 60
    batches = QuestionGeneratorService._group_into_batches(blueprint, MAX_BATCH_SIZE)
    assert len(batches) == 5
    assert all(len(b) == 3 for b in batches)


@pytest.mark.anyio
async def test_batched_semantic_validation_reconciles_mcq_and_omitted_slots(monkeypatch):
    b1 = BlueprintItem(
        slot_index=1,
        test_id=1,
        unit_id=1,
        unit_title="Unit 1",
        question_type=QuestionType.MCQ,
        difficulty=TestDifficulty.EASY,
        marks=2,
        target_topic_id=11,
        target_topic_title="Topic A",
    )
    q1 = GeneratedQuestionItem(
        slot_index=1,
        question_type=QuestionType.MCQ,
        difficulty=TestDifficulty.EASY,
        marks=2,
        primary_topic_id=11,
        question_text="What is 2+2?",
        options=["1", "2", "3", "4"],
        correct_answer="4",
        explanation="2+2 equals 4.",
    )
    b2 = BlueprintItem(
        slot_index=2,
        test_id=1,
        unit_id=1,
        unit_title="Unit 1",
        question_type=QuestionType.SHORT_ANSWER,
        difficulty=TestDifficulty.MEDIUM,
        marks=4,
        target_topic_id=12,
        target_topic_title="Topic B",
    )
    q2 = GeneratedQuestionItem(
        slot_index=2,
        question_type=QuestionType.SHORT_ANSWER,
        difficulty=TestDifficulty.MEDIUM,
        marks=4,
        primary_topic_id=12,
        question_text="Explain Topic B.",
        reference_answer="Topic B explanation.",
        explanation="Covers Topic B.",
    )

    mock_res = BatchQuestionValidationResult(
        results=[
            BatchQuestionValidationItem(
                slot_index=1,
                valid=True,
                independently_determined_answer="3",  # mismatch -> must fail closed!
            )
            # slot_index=2 intentionally omitted -> must fail closed!
        ]
    )

    with patch.object(
        AIExecutionController,
        "execute_structured",
        new=AsyncMock(return_value=(mock_res, None)),
    ):
        out = await SemanticQuestionValidator.validate_batch(
            items=[(b1, q1), (b2, q2)],
            subject_name="Test Subject",
            unit_title="Unit 1",
            perform_semantic_ai_check=True,
        )

    assert out[1].valid is False
    assert any("mismatch" in iss.lower() for iss in out[1].issues)
    assert out[2].valid is False
    assert any("omitted" in iss.lower() for iss in out[2].issues)


def test_exam_operation_context_rehydrates_across_restart(mem_session: Session):
    student = Student(email="rehydrate@example.com", hashed_password="x", full_name="Rehydrate")
    mem_session.add(student)
    mem_session.commit()
    mem_session.refresh(student)

    subj = Subject(student_id=student.id, name="Embedded Systems")
    mem_session.add(subj)
    mem_session.commit()
    mem_session.refresh(subj)

    test = Test(
        student_id=student.id,
        subject_id=subj.id,
        title="60M Exam",
        scope="full_subject",
        difficulty="medium",
        time_limit_mins=90,
        total_questions=15,
        total_marks=60,
        configuration_json="{}",
        distribution_plan_json="{}",
    )
    mem_session.add(test)
    mem_session.commit()
    mem_session.refresh(test)

    for i in range(4):
        mem_session.add(
            AIOperation(
                operation_id=f"exam-gen-{test.id}-prev-{i}",
                student_id=student.id,
                subject_id=subj.id,
                task_category="question_generation",
                execution_mode="restricted_dev_live",
                status="completed",
                actual_calls_count=1,
                total_tokens=1200,
                created_at=datetime.now(timezone.utc),
            )
        )
    mem_session.commit()

    op_ctx = QuestionGeneratorService._init_operation_context(
        session=mem_session,
        test=test,
        student_id=student.id,
        subject_name=subj.name,
        num_batches=5,
        num_questions=15,
        operation_context=None,
    )
    assert op_ctx.calls_made == 4
    assert op_ctx.tokens_consumed == 4800


def test_workflow_availability_checks_task_authorization(monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "AI_RESTRICTED_LEARN_NOTES_ONLY", False)

    avail = _build_workflow_availability(AIMode.RESTRICTED_DEV_LIVE, True, None)
    assert avail["learn"]["can_generate"] is True
    assert avail["notes"]["can_generate"] is True
    assert avail["revision"]["can_generate"] is True
    assert avail["practice"]["can_generate"] is True
    assert avail["exam_resources"]["can_generate"] is True
