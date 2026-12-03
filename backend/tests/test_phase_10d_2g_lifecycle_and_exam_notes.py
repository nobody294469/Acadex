import json
import uuid
import pytest
from unittest.mock import patch
from sqlmodel import Session, SQLModel, create_engine, select
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIQuotaReservation
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.schemas.question import (
    BatchQuestionValidationItem,
    BatchQuestionValidationResult,
    GeneratedQuestionItem,
    QuestionBatchGenerationResponse,
    QuestionValidationResult,
)
from app.schemas.study_guide import (
    GenerationScopeInput,
    StudyGuideCreateRequest,
    StudyGuideSectionContent,
    TopicContentBlock,
)
from app.schemas.test import QuestionType, TestDifficulty
from app.services.ai.errors import AIRateLimitError, AITimeoutError, InvalidStructuredOutputError, ProviderNotConfiguredError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.types import (
    AIOperationContext,
    AIResponseMetadata,
    AIUsageMetadata,
    EducationalTaskCategory,
)
from app.services.llm_client import reset_llm_client
from app.services.question_generator_service import QuestionGeneratorService
from app.services.study_guide_service import StudyGuideService


@pytest.fixture
def mem_session():
    AIHealthTracker._health_map.clear()
    reset_llm_client()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def _configure_restricted_live(monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-dummy-key")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "GROQ_ENABLED", False)
    monkeypatch.setattr(settings, "OPENROUTER_ENABLED", False)
    monkeypatch.setattr(settings, "AI_RESTRICTED_LEARN_NOTES_ONLY", False)
    monkeypatch.setattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 12)
    monkeypatch.setattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", 35)
    monkeypatch.setattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", 80000)
    monkeypatch.setattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", 1)
    monkeypatch.setattr(settings, "AI_MAX_RETRIES", 0)


def _seed_two_unit_course(session: Session):
    student = Student(email=f"qa_{uuid.uuid4().hex[:6]}@example.com", hashed_password="x", full_name="QA")
    session.add(student)
    session.commit()
    session.refresh(student)

    subj = Subject(student_id=student.id, name="Embedded System Design")
    session.add(subj)
    session.commit()
    session.refresh(subj)

    u1 = Unit(subject_id=subj.id, title="Unit I: Intro", order=1)
    u2 = Unit(subject_id=subj.id, title="Unit II: ARM Cortex", order=2)
    session.add_all([u1, u2])
    session.commit()
    session.refresh(u1)
    session.refresh(u2)

    t1 = Topic(unit_id=u1.id, title="CISC vs RISC", order=1)
    t2 = Topic(unit_id=u2.id, title="Cortex-M4 Architecture", order=1)
    session.add_all([t1, t2])
    session.commit()
    session.refresh(t1)
    session.refresh(t2)
    return student, subj, u1, u2, t1, t2


def _make_60m_test(session: Session, student_id: int, subj_id: int, u1: Unit, u2: Unit, t1: Topic, t2: Topic) -> Test:
    config = {
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 90,
        "total_questions": 6,
        "total_marks": 60,
        "selected_unit_ids": [u1.id, u2.id],
        "type_distribution": [
            {"question_type": "mcq", "count": 2, "marks_each": 5},
            {"question_type": "short_answer", "count": 2, "marks_each": 10},
            {"question_type": "long_answer", "count": 2, "marks_each": 15},
        ],
    }
    plan = {
        "total_questions": 6,
        "total_marks": 60,
        "eligible_unit_ids": [u1.id, u2.id],
        "selected_topic_ids": [t1.id, t2.id],
        "by_question_type": [
            {"question_type": "mcq", "question_count": 2, "marks_per_question": 5, "total_marks": 10, "unit_allocations": []},
            {"question_type": "short_answer", "question_count": 2, "marks_per_question": 10, "total_marks": 20, "unit_allocations": []},
            {"question_type": "long_answer", "question_count": 2, "marks_per_question": 15, "total_marks": 30, "unit_allocations": []},
        ],
        "by_unit": [
            {"unit_id": u1.id, "unit_title": u1.title, "unit_order": 1, "total_questions": 3, "total_marks": 30, "type_breakdown": []},
            {"unit_id": u2.id, "unit_title": u2.title, "unit_order": 2, "total_questions": 3, "total_marks": 30, "type_breakdown": []},
        ],
        "planned_slots": [
            {"slot_index": 1, "question_type": "mcq", "unit_id": u1.id, "unit_title": u1.title, "topic_id": t1.id, "topic_title": t1.title, "marks": 5, "difficulty": "medium"},
            {"slot_index": 2, "question_type": "short_answer", "unit_id": u1.id, "unit_title": u1.title, "topic_id": t1.id, "topic_title": t1.title, "marks": 10, "difficulty": "medium"},
            {"slot_index": 3, "question_type": "long_answer", "unit_id": u1.id, "unit_title": u1.title, "topic_id": t1.id, "topic_title": t1.title, "marks": 15, "difficulty": "medium"},
            {"slot_index": 4, "question_type": "mcq", "unit_id": u2.id, "unit_title": u2.title, "topic_id": t2.id, "topic_title": t2.title, "marks": 5, "difficulty": "medium"},
            {"slot_index": 5, "question_type": "short_answer", "unit_id": u2.id, "unit_title": u2.title, "topic_id": t2.id, "topic_title": t2.title, "marks": 10, "difficulty": "medium"},
            {"slot_index": 6, "question_type": "long_answer", "unit_id": u2.id, "unit_title": u2.title, "topic_id": t2.id, "topic_title": t2.title, "marks": 15, "difficulty": "medium"},
        ],
    }
    test = Test(
        student_id=student_id,
        subject_id=subj_id,
        title="60-Mark Exam",
        scope="entire_syllabus",
        difficulty="medium",
        time_limit_mins=90,
        total_questions=6,
        total_marks=60,
        configuration_json=json.dumps(config),
        distribution_plan_json=json.dumps(plan),
    )
    session.add(test)
    session.commit()
    session.refresh(test)
    return test


@pytest.mark.anyio
async def test_sequential_60m_exam_generation_validation_then_notes_succeeds(mem_session: Session, monkeypatch):
    _configure_restricted_live(monkeypatch)
    student, subj, u1, u2, t1, t2 = _seed_two_unit_course(mem_session)
    test = _make_60m_test(mem_session, student.id, subj.id, u1, u2, t1, t2)

    blueprint = QuestionGeneratorService.construct_blueprint(mem_session, test)
    bp_by_unit = {}
    for b in blueprint:
        bp_by_unit.setdefault(b.unit_id, []).append(b)

    class StubProvider:
        def is_configured(self):
            return True

        async def generate_structured(self, system_prompt, user_prompt, response_schema, model, **kwargs):
            meta = AIResponseMetadata(
                provider_id="gemini",
                model_id=model,
                execution_mode="restricted_dev_live",
                usage=AIUsageMetadata(input_tokens=200, output_tokens=300, total_tokens=500),
                provenance="ai_live",
            )
            if response_schema is QuestionBatchGenerationResponse:
                # Determine which unit batch by prompt text
                unit_id = u1.id if u1.title in user_prompt else u2.id
                topic_id = t1.id if unit_id == u1.id else t2.id
                items = []
                distinct_prompts = [
                    "Compare Harvard and Von Neumann bus architectures for slot 1.",
                    "Derive Thumb-2 16-bit and 32-bit instruction density gains for slot 2.",
                    "Design an NVIC interrupt priority grouping scheme for slot 3.",
                    "Calculate Cortex-M4 FPU floating-point pipeline throughput for slot 4.",
                    "Configure SysTick reload timer registers for 1ms tick in slot 5.",
                    "Implement memory-mapped GPIO port toggling with BSRR in slot 6.",
                ]
                for b in bp_by_unit[unit_id]:
                    items.append(
                        GeneratedQuestionItem(
                            slot_index=b.slot_index,
                            question_type=b.question_type,
                            difficulty=b.difficulty,
                            marks=b.marks,
                            primary_topic_id=topic_id,
                            question_text=distinct_prompts[b.slot_index - 1],
                            options=["Option A (Correct)", "Option B", "Option C", "Option D"] if b.question_type == QuestionType.MCQ else None,
                            correct_answer="Option A (Correct)" if b.question_type == QuestionType.MCQ else None,
                            reference_answer="Comprehensive university-grade reference answer covering all required steps and principles." if b.question_type != QuestionType.MCQ else None,
                            rubric=["Milestone 1: Concept", "Milestone 2: Analysis"] if b.question_type == QuestionType.LONG_ANSWER else None,
                            explanation="Clear and accurate academic explanation.",
                        )
                    )
                return QuestionBatchGenerationResponse(questions=items), meta

            if response_schema is BatchQuestionValidationResult:
                import re
                slots = [int(m) for m in re.findall(r"=== Slot (\d+) of", user_prompt)]
                ans_matches = re.findall(r"Correct Answer:\s*(.+)", user_prompt)
                results = []
                for idx, s in enumerate(slots):
                    ans = ans_matches[idx].strip() if idx < len(ans_matches) and ans_matches[idx].strip() != "None" else None
                    results.append(
                        BatchQuestionValidationItem(
                            slot_index=s,
                            valid=True,
                            independently_determined_answer=ans,
                        )
                    )
                return BatchQuestionValidationResult(results=results), meta

            if response_schema is QuestionValidationResult:
                import re
                m = re.search(r"Correct Answer:\s*(.+)", user_prompt)
                ans = m.group(1).strip() if m and m.group(1).strip() != "None" else None
                return (
                    QuestionValidationResult(
                        valid=True,
                        independently_determined_answer=ans,
                    ),
                    meta,
                )

            if response_schema is StudyGuideSectionContent:
                return (
                    StudyGuideSectionContent(
                        section_title="Unit II Notes",
                        overview="Concise overview.",
                        topic_blocks=[
                            TopicContentBlock(
                                topic_id=t2.id,
                                topic_title=t2.title,
                                explanation="Detailed explanation of Cortex-M4.",
                                formulas=[r"\text{Execution Time} = \text{Instruction Count} \times \text{CPI} \times \text{Clock Period}"],
                            )
                        ],
                    ),
                    meta,
                )
            raise AssertionError(f"Unexpected schema {response_schema}")

    with patch.object(ProviderRegistry, "get", return_value=StubProvider()):
        exam_res = await QuestionGeneratorService.generate_test_questions(
            session=mem_session,
            test_id=test.id,
            student_id=student.id,
            perform_semantic_ai_check=True,
        )
        assert exam_res.generation_status == "completed"
        assert len(exam_res.questions) == 6

        # Immediately generate Notes afterwards under MAX_CONCURRENT_OPS_PER_STUDENT=1
        notes_req = StudyGuideCreateRequest(
            subject_id=subj.id,
            material_type="notes_guide",
            scope=GenerationScopeInput(scope_type="unit", unit_id=u2.id, topic_ids=[]),
            study_purpose="exam_prep",
            format_or_mode="exam_oriented",
            detail_level="standard",
            reuse_strategy="generate_missing",
        )
        notes_res = await StudyGuideService.create_and_generate(mem_session, student, notes_req)
        assert notes_res.status == "completed"
        assert notes_res.completed_sections == 1
        assert notes_res.provenance == "ai_live"

    snap = AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)
    assert snap["active_concurrent"] == 0
    assert snap["hourly_used"] == 5  # 2 gen + 2 val + 1 notes
    assert mem_session.exec(select(AIOperation).where(AIOperation.status == "in_progress")).all() == []
    assert mem_session.exec(select(AIQuotaReservation).where(AIQuotaReservation.status == "active")).all() == []


@pytest.mark.anyio
async def test_failed_execution_and_candidate_exclusion_never_leave_in_progress_op(mem_session: Session, monkeypatch):
    _configure_restricted_live(monkeypatch)
    student, subj, u1, u2, t1, t2 = _seed_two_unit_course(mem_session)

    # 1. ProviderNotConfiguredError when non-validation task excludes sole model
    ctx_fail_resolve = AIOperationContext(
        operation_id="op-fail-resolve",
        student_id=student.id,
        subject_id=subj.id,
        task=EducationalTaskCategory.DETAILED_EXPLANATION,
        exclude_models=["gemini-3.5-flash-lite"],
    )
    with pytest.raises(ProviderNotConfiguredError):
        await AIExecutionController.execute_structured(
            context=ctx_fail_resolve,
            system_prompt="sys",
            user_prompt="usr",
            response_schema=StudyGuideSectionContent,
            session=mem_session,
        )
    assert mem_session.exec(select(AIOperation).where(AIOperation.status == "in_progress")).all() == []

    # 2. Timeout / InvalidStructuredOutputError also finalizes operation and releases concurrency slot
    class TimeoutStub:
        def is_configured(self):
            return True

        async def generate_structured(self, *args, **kwargs):
            raise AITimeoutError("Simulated timeout")

    with patch.object(ProviderRegistry, "get", return_value=TimeoutStub()):
        ctx_timeout = AIOperationContext(
            operation_id="op-timeout",
            student_id=student.id,
            subject_id=subj.id,
            task=EducationalTaskCategory.NOTES_GENERATION,
        )
        with pytest.raises(AITimeoutError):
            await AIExecutionController.execute_structured(
                context=ctx_timeout,
                system_prompt="sys",
                user_prompt="usr",
                response_schema=StudyGuideSectionContent,
                session=mem_session,
            )

    assert mem_session.exec(select(AIOperation).where(AIOperation.status == "in_progress")).all() == []
    assert AIQuotaManager.get_student_quota_snapshot(mem_session, student.id)["active_concurrent"] == 0
