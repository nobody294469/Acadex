"""Offline regression tests for Practice examination lifecycle, budget accounting,
provider authorization, partial progress preservation, and format suitability.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.config import settings
from app.models.ai_usage import AIOperation
from app.models.question import Question
from app.models.student import Student
from app.models.subject import Subject, Topic, Unit
from app.models.test import Test
from app.schemas.question import (
    BatchQuestionValidationItem,
    BatchQuestionValidationResult,
    GeneratedQuestionItem,
    QuestionBatchGenerationResponse,
    QuestionValidationResult,
)
from app.schemas.test import (
    QuestionEmphasis,
    QuestionType,
    QuestionTypeConfig,
    TestConfigureRequest as ConfigureTestRequest,
    TestDifficulty,
    TestScope as ExamScope,
)
from app.services.ai.errors import AIRateLimitError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.router import AIMode, AIRouter
from app.services.ai.types import (
    AIOperationContext,
    AIResponseMetadata,
    AIUsageMetadata,
    AcademicDomain,
    AuthorizationEnvironment,
    EducationalTaskCategory,
)
from app.services.question_generator_service import QuestionGeneratorService
from app.services.test_service import TestService


def _make_engine():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_esd_unit4(session: Session):
    student = Student(email=f"esd_{uuid.uuid4().hex[:6]}@example.com", full_name="ESD Student", hashed_password="h")
    session.add(student)
    session.flush()
    subj = Subject(student_id=student.id, name="Imported Course", code="ES401")
    session.add(subj)
    session.flush()
    u4 = Unit(subject_id=subj.id, title="Unit 4: ARM cortex (04 Hours)", order=4)
    session.add(u4)
    session.flush()
    t1 = Topic(unit_id=u4.id, title="Introduction to Cortex M4 architecture", order=1)
    t2 = Topic(unit_id=u4.id, title="Interrupt Structure", order=2)
    t3 = Topic(unit_id=u4.id, title="CMSIS Structure", order=3)
    t4 = Topic(unit_id=u4.id, title="GPIO programming", order=4)
    session.add_all([t1, t2, t3, t4])
    session.commit()
    return student, subj, u4, [t1, t2, t3, t4]


def test_embedded_systems_domain_inference_and_groq_exclusion():
    # Even with generic subject name "Imported Course" and "GPIO programming",
    # ARM cortex / GPIO / CMSIS must infer EMBEDDED_SYSTEMS, not COMPUTER_SCIENCE.
    assert AIRouter.infer_academic_domain("Imported Course", "Unit 4: ARM cortex (04 Hours)", "GPIO programming") == AcademicDomain.EMBEDDED_SYSTEMS
    assert AIRouter.infer_academic_domain("Imported Course", "Unit 4: ARM cortex (04 Hours)", "CMSIS Structure") == AcademicDomain.EMBEDDED_SYSTEMS

    for task in (
        EducationalTaskCategory.QUESTION_GENERATION,
        EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
        EducationalTaskCategory.QUESTION_VALIDATION,
        EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
    ):
        chain = AIRouter.get_candidate_chain_for_task(task, AcademicDomain.EMBEDDED_SYSTEMS)
        assert all(pid != "groq" for pid, _ in chain)

        ctx = AIOperationContext(
            operation_id=f"auth-{task.value}",
            task=task,
            academic_domain=AcademicDomain.EMBEDDED_SYSTEMS,
            output_token_budget=2000,
        )
        ok, reason = ModelRegistry.is_eligible_for_context(
            "openai/gpt-oss-120b",
            ctx,
            AuthorizationEnvironment.RESTRICTED_DEV,
        )
        assert ok is False
        assert "embedded_systems" in reason.lower()


def test_question_validation_falls_back_to_gemini_when_groq_unhealthy(monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GROQ_ENABLED", True)
    monkeypatch.setattr(settings, "OPENROUTER_ENABLED", False)
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)

    engine = _make_engine()
    with Session(engine) as session:
        ctx = AIOperationContext(
            operation_id="val-fallback-test",
            task=EducationalTaskCategory.QUESTION_VALIDATION,
            academic_domain=AcademicDomain.COMPUTER_SCIENCE,
            output_token_budget=1024,
            exclude_models=["gemini-3.5-flash-lite"],
        )
        with patch("app.services.ai.health_tracker.AIHealthTracker.is_healthy", side_effect=lambda pid: pid != "groq"):
            with patch("app.services.ai.quota_manager.AIQuotaManager.check_provider_quota", return_value=(True, "ok")):
                eligible, diag = AIExecutionController._resolve_candidates_with_diagnostics(ctx, session)
                assert eligible == [("gemini", "gemini-3.5-flash-lite")]
                assert diag.get("excluded_model_fallback_single_provider") is True


def test_reused_test_id_and_force_regenerate_budget_isolation():
    engine = _make_engine()
    with Session(engine) as session:
        student, subj, u4, topics = _seed_esd_unit4(session)
        now = datetime.now(timezone.utc)

        # Simulate 14 historical operations from an older/deleted test that had id=1
        for i in range(14):
            session.add(
                AIOperation(
                    operation_id=f"exam-gen-1-old-{i}",
                    student_id=student.id,
                    subject_id=subj.id,
                    task_category="numerical_question_generation",
                    execution_mode="restricted_dev_live",
                    status="failed",
                    actual_calls_count=1,
                    total_tokens=2000,
                    created_at=now - timedelta(minutes=10 - (i * 0.1)),
                )
            )
        test = Test(
            id=1,
            student_id=student.id,
            subject_id=subj.id,
            title="Four Long-Answer Exam",
            scope="select_units",
            difficulty="hard",
            time_limit_mins=30,
            total_questions=4,
            total_marks=20,
            configuration_json="{}",
            distribution_plan_json="{}",
            created_at=now,
            updated_at=now,
        )
        session.add(test)
        session.commit()

        # New test with reused id=1 must NOT inherit pre-creation operations
        fresh_ctx = QuestionGeneratorService._init_operation_context(
            session=session,
            test=test,
            student_id=student.id,
            subject_name=subj.name,
            num_batches=1,
            num_questions=4,
            operation_context=None,
            rehydrate_prior_ops=True,
        )
        assert fresh_ctx.calls_made == 0
        assert fresh_ctx.tokens_consumed == 0

        # Operations created AFTER test.created_at ARE preserved for resume
        session.add(
            AIOperation(
                operation_id="exam-gen-1-current-0",
                student_id=student.id,
                subject_id=subj.id,
                task_category="question_generation",
                execution_mode="restricted_dev_live",
                status="completed",
                actual_calls_count=1,
                total_tokens=1500,
                created_at=now + timedelta(seconds=5),
            )
        )
        session.commit()

        resumed_ctx = QuestionGeneratorService._init_operation_context(
            session=session,
            test=test,
            student_id=student.id,
            subject_name=subj.name,
            num_batches=1,
            num_questions=4,
            operation_context=None,
            rehydrate_prior_ops=True,
        )
        assert resumed_ctx.calls_made == 1
        assert resumed_ctx.tokens_consumed == 1500

        # Explicit regeneration (rehydrate_prior_ops=False) starts a fresh logical budget
        regen_ctx = QuestionGeneratorService._init_operation_context(
            session=session,
            test=test,
            student_id=student.id,
            subject_name=subj.name,
            num_batches=1,
            num_questions=4,
            operation_context=None,
            rehydrate_prior_ops=False,
        )
        assert regen_ctx.calls_made == 0


def test_four_long_answer_generation_efficiency_and_partial_resume_on_rate_limit(monkeypatch):
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    async def _run():
        engine = _make_engine()
        with Session(engine) as session:
            student, subj, u4, topics = _seed_esd_unit4(session)
            req = ConfigureTestRequest(
                title="ESD Unit 4 Long Answer",
                scope=ExamScope.SELECT_UNITS,
                selected_unit_ids=[u4.id],
                difficulty=TestDifficulty.HARD,
                question_types=[
                    QuestionTypeConfig(
                        question_type=QuestionType.LONG_ANSWER,
                        question_count=4,
                        marks_per_question=5,
                    )
                ],
                time_limit_mins=30,
                question_emphasis=QuestionEmphasis.APPLICATION,
            )
            test_read = TestService.create_test_configuration(session, subj.id, student, req)

            calls = []
            fail_validation_slot4 = True

            async def fake_execute(context, system_prompt, user_prompt, response_schema, session=None):
                calls.append((context.task.value, response_schema.__name__))
                if response_schema.__name__ == "QuestionBatchGenerationResponse":
                    # Determine which slots were requested in prompt
                    is_repair_or_resume = ("-r" in context.operation_id) or (not fail_validation_slot4)
                    selected_pairs = [(4, topics[3])] if is_repair_or_resume else list(enumerate(topics, start=1))
                    questions = [
                        GeneratedQuestionItem(
                            slot_index=idx,
                            question_type=QuestionType.LONG_ANSWER,
                            difficulty=TestDifficulty.HARD,
                            marks=5,
                            primary_topic_id=t.id,
                            question_text=f"Explain {t.title} in ARM Cortex-M4 (call {len(calls)}) with register-level workflow and diagram.",
                            reference_answer=f"Detailed reference answer for {t.title} covering NVIC/CMSIS/GPIO registers.",
                            rubric=[f"Architecture concept ({t.title})", "Register/workflow steps", "Edge case"],
                        )
                        for idx, t in selected_pairs
                    ]
                    res = QuestionBatchGenerationResponse(questions=questions)
                elif response_schema.__name__ == "BatchQuestionValidationResult":
                    if fail_validation_slot4:
                        # Approve slots 1-3, reject slot 4 academically on first pass to test repair + rate-limit
                        res = BatchQuestionValidationResult(
                            results=[
                                BatchQuestionValidationItem(slot_index=1, valid=True, severity="none", syllabus_alignment=True),
                                BatchQuestionValidationItem(slot_index=2, valid=True, severity="none", syllabus_alignment=True),
                                BatchQuestionValidationItem(slot_index=3, valid=True, severity="none", syllabus_alignment=True),
                                BatchQuestionValidationItem(slot_index=4, valid=False, issues=["Needs explicit PUPDR step"], severity="medium", syllabus_alignment=True),
                            ]
                        )
                    else:
                        res = BatchQuestionValidationResult(
                            results=[
                                BatchQuestionValidationItem(slot_index=4, valid=True, severity="none", syllabus_alignment=True),
                            ]
                        )
                else:
                    # Single-slot validation during repair: simulate provider rate-limit
                    if fail_validation_slot4:
                        raise AIRateLimitError("Provider 'gemini' rate-limited, retry in 10s.")
                    res = QuestionValidationResult(valid=True, severity="none", syllabus_alignment=True)

                meta = AIResponseMetadata(
                    provider_id="gemini",
                    model_id="gemini-3.5-flash-lite",
                    execution_mode="restricted_dev_live",
                    correlation_id=context.operation_id,
                    usage=AIUsageMetadata(input_tokens=600, output_tokens=900, total_tokens=1500),
                )
                context.record_call_consumption(1500)
                context.tokens_consumed += 1500
                return res, meta

            class _FakeLLMClient:
                async def generate_structured_with_meta(
                    self, *, system_prompt, user_prompt, response_schema, task, student_id=None, subject_id=None, session=None, context=None
                ):
                    return await fake_execute(context, system_prompt, user_prompt, response_schema, session=session)

            with (
                patch("app.services.ai.router.AIRouter.get_execution_mode", return_value=AIMode.RESTRICTED_DEV_LIVE),
                patch("app.services.question_generator_service.get_llm_client", return_value=_FakeLLMClient()),
                patch("app.services.ai.execution_controller.AIExecutionController.execute_structured", side_effect=fake_execute),
            ):
                    # Run 1: Slots 1-3 approved, Slot 4 hits AIRateLimitError on repair validation ->
                    # MUST stop immediately (NO 3 repair attempts) and preserve Slots 1-3!
                    with pytest.raises(HTTPException) as exc_info:
                        await QuestionGeneratorService.generate_test_questions(
                            session=session, test_id=test_read.id, student_id=student.id
                        )
                    assert "rate-limited" in exc_info.value.detail.lower()
                    repair_gen_calls = [c for c in calls if c[0] == "question_generation"]
                    assert len(repair_gen_calls) == 2  # 1 initial batch + 1 repair attempt (not 3!)

                    saved_partial = session.exec(
                        select(Question).where(Question.test_id == test_read.id).order_by(Question.slot_index)
                    ).all()
                    assert [q.slot_index for q in saved_partial] == [1, 2, 3]
                    assert session.get(Test, test_read.id).generation_status == "failed"

                    # Run 2 (Resume): only Slot 4 is pending -> 1 batch gen + 1 batch val = 2 calls!
                    calls.clear()
                    fail_validation_slot4 = False
                    res2 = await QuestionGeneratorService.generate_test_questions(
                        session=session, test_id=test_read.id, student_id=student.id, force_regenerate=False
                    )
                    assert len(res2.questions) == 4
                    assert len(calls) == 2
                    assert session.get(Test, test_read.id).generation_status == "completed"

    asyncio.run(_run())


def test_numerical_format_suitability_warning_preserves_user_selection():
    engine = _make_engine()
    with Session(engine) as session:
        student, subj, u4, _ = _seed_esd_unit4(session)
        req = ConfigureTestRequest(
            title="ESD Numerical Suitability",
            scope=ExamScope.SELECT_UNITS,
            selected_unit_ids=[u4.id],
            difficulty=TestDifficulty.HARD,
            question_types=[
                QuestionTypeConfig(
                    question_type=QuestionType.NUMERICAL,
                    question_count=6,
                    marks_per_question=5,
                )
            ],
            time_limit_mins=10,
            question_emphasis=QuestionEmphasis.APPLICATION,
        )
        plan = TestService.preview_test_distribution(session, subj.id, student.id, req)
        assert plan.total_questions == 6
        assert plan.by_question_type[0].question_type == QuestionType.NUMERICAL
        assert any("Numerical format selected" in w for w in plan.warnings)


def test_rubric_integrity_parsing_full_marks_and_malformed_rejection():
    import json
    from app.models.question import Question
    from app.schemas.evaluation import LongAnswerEvaluationOutput, RubricCriterionResult
    from app.schemas.question import BlueprintItem
    from app.services.evaluation_service import EvaluationError, evaluate_long_answer, parse_and_validate_rubric_criteria
    from app.services.question_validator import QuestionValidator

    # 1. Explicit fractional rubric weights sum to 5.0 (not floor-divided to 1+1+1=3)
    parsed = parse_and_validate_rubric_criteria(
        [
            "Explains Harvard architecture (1.5 marks)",
            "Details 3-stage pipeline (1.5 marks)",
            "Analyzes Bus Matrix determinism (2.0 marks)",
        ],
        5.0,
    )
    assert [c["marks"] for c in parsed] == [1.5, 1.5, 2.0]
    assert sum(c["marks"] for c in parsed) == 5.0

    # 2. Plain-text rubric without numbers distributes 5.0 evenly with exact sum
    plain = parse_and_validate_rubric_criteria(["Point A", "Point B", "Point C"], 5.0)
    assert round(sum(c["marks"] for c in plain), 2) == 5.0

    # 3. Malformed explicit rubric (1+1+1=3 != 5) is rejected (never silently normalized)
    with pytest.raises(EvaluationError, match="Malformed rubric"):
        parse_and_validate_rubric_criteria(
            ["Criterion A (1.0 mark)", "Criterion B (1.0 mark)", "Criterion C (1.0 mark)"],
            5.0,
        )

    bp = BlueprintItem(
        test_id=1,
        slot_index=1,
        unit_id=1,
        unit_title="Unit 4: ARM cortex",
        target_topic_id=1,
        target_topic_title="Interrupt Structure",
        question_type=QuestionType.LONG_ANSWER,
        difficulty=TestDifficulty.HARD,
        marks=5,
    )
    bad_q = GeneratedQuestionItem(
        slot_index=1,
        question_type=QuestionType.LONG_ANSWER,
        difficulty=TestDifficulty.HARD,
        marks=5,
        primary_topic_id=1,
        question_text="Explain NVIC interrupt priority management and tail-chaining.",
        reference_answer="Complete model answer covering NVIC priority, stacking, and ~6-cycle tail-chaining.",
        rubric=["Part A (1.0 mark)", "Part B (1.0 mark)", "Part C (1.0 mark)"],
    )
    ok_gen, err_gen = QuestionValidator.validate_candidate(bad_q, bp, {1}, [])
    assert ok_gen is False
    assert "does not match allocated question marks" in err_gen

    # 4. Full-marks evaluation (5.0/5.0) succeeds; out-of-bounds criterion (2.0 > 1.5) fails
    q_db = Question(
        id=99,
        test_id=1,
        unit_id=1,
        primary_topic_id=1,
        slot_index=1,
        question_type="long_answer",
        difficulty="hard",
        marks=5,
        question_text="Explain Harvard architecture and bus matrix in Cortex-M4.",
        correct_answer="Model reference answer.",
        rubric_json=json.dumps([
            "Explains Harvard architecture (1.5 marks)",
            "Details 3-stage pipeline (1.5 marks)",
            "Analyzes Bus Matrix determinism (2.0 marks)",
        ]),
    )

    class _EvalFakeLLM:
        def __init__(self, out):
            self._out = out

        async def generate_structured_with_meta(self, **kwargs):
            return self._out, AIResponseMetadata(
                provider_id="mock",
                model_id="mock-academic-engine",
                execution_mode="mock",
                correlation_id="eval-test",
                usage=AIUsageMetadata(input_tokens=100, output_tokens=50, total_tokens=150),
            )

    full_out = LongAnswerEvaluationOutput(
        awarded_marks=5.0,
        feedback="Complete and accurate explanation across all criteria.",
        missing_points=[],
        rubric_results=[
            RubricCriterionResult(criterion="Harvard", satisfied=True, marks_awarded=1.5, evidence="Accurate."),
            RubricCriterionResult(criterion="Pipeline", satisfied=True, marks_awarded=1.5, evidence="Accurate."),
            RubricCriterionResult(criterion="Bus Matrix", satisfied=True, marks_awarded=2.0, evidence="Accurate."),
        ],
    )
    with patch("app.services.evaluation_service.get_llm_client", return_value=_EvalFakeLLM(full_out)):
        awarded, outcome, *_ = asyncio.run(evaluate_long_answer(q_db, "Complete student answer."))
        assert awarded == 5.0
        assert outcome == "correct"

    bad_crit_out = LongAnswerEvaluationOutput(
        awarded_marks=5.0,
        feedback="Partial coverage.",
        missing_points=[],
        rubric_results=[
            RubricCriterionResult(criterion="Harvard", satisfied=True, marks_awarded=2.0, evidence="Exceeds 1.5 max."),
            RubricCriterionResult(criterion="Pipeline", satisfied=True, marks_awarded=1.5, evidence="Ok."),
            RubricCriterionResult(criterion="Bus Matrix", satisfied=True, marks_awarded=1.5, evidence="Ok."),
        ],
    )
    with patch("app.services.evaluation_service.get_llm_client", return_value=_EvalFakeLLM(bad_crit_out)):
        with pytest.raises(EvaluationError, match="exceeds criterion max"):
            asyncio.run(evaluate_long_answer(q_db, "Student answer."))
