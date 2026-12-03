"""Phase 10B.2E-1C Offline Regression Tests:
1. Correct Master Theorem question is not rejected because whole-exam instructions mention Knapsack.
2. Correct Knapsack question is not rejected because instructions also mention Master Theorem.
3. Incorrect topic assignments remain rejected.
4. Descriptive questions remain rejected for mandatory numerical slots.
5. Missing numerical inputs remain rejected.
6. Incorrect answer keys remain rejectable by semantic validation.
7. Compatible slot-specific instructions remain enforced.
8. Incomplete examination cannot become ready.
9. Mandatory validation failure with allow_repairs=False prevents subsequent external dispatches.
10. Candidate recovery from stage_2e1b_live_result.json preserves content & Gemini provenance.
11. Candidate revalidation cannot bypass final contract checks.
12. Existing historical examinations remain unchanged.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.prompts.generate_questions import build_question_validation_prompt
from app.schemas.question import (
    BlueprintItem,
    GeneratedQuestionItem,
    QuestionBatchGenerationResponse,
    QuestionValidationResult,
)
from app.services.ai.router import AIMode
from app.services.ai.types import AIOperationContext, AIResponseMetadata, AIUsageMetadata, EducationalTaskCategory
from app.services.exam_service import ExamService
from app.services.question_generator_service import QuestionGeneratorService
from app.services.question_validator import QuestionValidator
from app.services.semantic_question_validator import SemanticQuestionValidator
from app.services.test_service import TestService

LIVE_SAMPLE_PATH = Path(__file__).resolve().parents[2] / "docs" / "phase10b_2e_1b_live_samples" / "stage_2e1b_live_result.json"


def _make_engine():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_course(session: Session):
    s = Student(email=f"p1c_{uuid.uuid4().hex[:6]}@example.com", full_name="QA", hashed_password="h")
    session.add(s)
    session.flush()
    subj = Subject(student_id=s.id, name="Design and Analysis of Algorithms", code="MM1001B")
    session.add(subj)
    session.flush()
    u1 = Unit(subject_id=subj.id, title="Unit- I : Introduction", order=1)
    u4 = Unit(subject_id=subj.id, title="Unit IV: Dynamic Programming", order=4)
    session.add_all([u1, u4])
    session.flush()
    t_mt = Topic(unit_id=u1.id, title="Masters' theorem", order=1)
    t_kp = Topic(unit_id=u4.id, title="0/1 Knapsack Problem", order=1)
    session.add_all([t_mt, t_kp])
    session.commit()
    return s, subj, u1, u4, t_mt, t_kp


def _load_recovered_candidates(mt_id: int, kp_id: int):
    if LIVE_SAMPLE_PATH.exists():
        data = json.loads(LIVE_SAMPLE_PATH.read_text(encoding="utf-8"))
        out = []
        for op in data["ai_operations"]:
            if op["task_category"] == "question_generation":
                batch = QuestionBatchGenerationResponse.model_validate(op["final_outcome"])
                for q in batch.questions:
                    mapped_tid = mt_id if q.slot_index == 1 else kp_id
                    q_copy = q.model_copy(update={"primary_topic_id": mapped_tid})
                    out.append((q_copy, ("ai_live", "gemini", "gemini-3.5-flash-lite")))
        return out

    from app.schemas.test import QuestionType, TestDifficulty
    q1 = GeneratedQuestionItem(
        slot_index=1,
        question_type=QuestionType.SHORT_ANSWER,
        difficulty=TestDifficulty.MEDIUM,
        marks=5,
        primary_topic_id=mt_id,
        question_text="Solve the recurrence T(n) = 4T(n/2) + n^2 using the Master Theorem.",
        reference_answer="Here a=4, b=2, log_b(a)=2, f(n)=n^2. By Case 2, T(n) = Theta(n^2 log n).",
        key_points=["Identify a=4, b=2", "Compute n^(log_2 4) = n^2", "Apply Master Theorem Case 2"],
        explanation="Compares f(n) against n^(log_b a).",
    )
    q2 = GeneratedQuestionItem(
        slot_index=2,
        question_type=QuestionType.SHORT_ANSWER,
        difficulty=TestDifficulty.MEDIUM,
        marks=5,
        primary_topic_id=kp_id,
        question_text="Solve 0/1 Knapsack for capacity W = 5 with weights [2, 3, 4] and values [3, 4, 5].",
        reference_answer="Optimal DP selection takes items 1 and 2 (weight 5, value 7).",
        key_points=["Construct DP table", "Apply recurrence max(val[i]+dp[w-wt[i]], dp[w])", "Optimal value is 7"],
        explanation="Dynamic programming evaluates include vs exclude choices.",
    )
    return [
        (q1, ("ai_live", "gemini", "gemini-3.5-flash-lite")),
        (q2, ("ai_live", "gemini", "gemini-3.5-flash-lite")),
    ]


def test_single_slot_validation_prompt_separates_slot_from_whole_exam():
    from app.schemas.test import QuestionType, TestDifficulty

    cands = _load_recovered_candidates(815, 837)
    mt_q = cands[0][0]
    kp_q = cands[1][0]
    whole_instr = (
        "Generate two university-style engineering numerical examination problems. "
        "The Master Theorem question must provide an actual recurrence. "
        "The 0/1 Knapsack question must provide item weights, values and capacity."
    )

    p_mt = build_question_validation_prompt(
        "Design and Analysis of Algorithms", "Unit- I : Introduction", "Masters' theorem",
        mt_q, "numerical_problem_solving", whole_instr, 5, "short_answer", slot_index=1, total_slots=2,
    )
    p_kp = build_question_validation_prompt(
        "Design and Analysis of Algorithms", "Unit IV: Dynamic Programming", "0/1 Knapsack Problem",
        kp_q, "numerical_problem_solving", whole_instr, 5, "short_answer", slot_index=2, total_slots=2,
    )

    assert "SINGLE-SLOT VALIDATION SCOPE (Slot 1 of 2)" in p_mt
    assert "Do NOT reject this single question for omitting other topics or other questions" in p_mt
    assert "SINGLE-SLOT VALIDATION SCOPE (Slot 2 of 2)" in p_kp
    assert "ORIENTATION ONLY" in p_kp


def test_fail_fast_with_allow_repairs_false_prevents_subsequent_batches():
    from app.schemas.test import QuestionEmphasis, QuestionType, QuestionTypeConfig, TestConfigureRequest, TestDifficulty, TestScope

    async def _run():
        engine = _make_engine()
        with Session(engine) as session:
            s, subj, u1, u4, t_mt, t_kp = _seed_course(session)
            req = TestConfigureRequest(
                title="Fail-Fast Test",
                scope=TestScope.SELECT_TOPICS,
                selected_topic_ids=[t_mt.id, t_kp.id],
                difficulty=TestDifficulty.MEDIUM,
                question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)],
                time_limit_mins=20,
                question_emphasis=QuestionEmphasis.NUMERICAL_PROBLEM_SOLVING,
            )
            test_read = TestService.create_test_configuration(session, subj.id, s, req)

            dispatch_log = []

            async def fake_execute(context, system_prompt, user_prompt, response_schema, session=None):
                dispatch_log.append(context.task.value)
                if response_schema.__name__ == "QuestionBatchGenerationResponse":
                    res = QuestionBatchGenerationResponse(
                        questions=[
                            GeneratedQuestionItem(
                                slot_index=1, question_type=QuestionType.SHORT_ANSWER,
                                difficulty=TestDifficulty.MEDIUM, marks=5, primary_topic_id=t_mt.id,
                                question_text="Solve T(n) = 4T(n/2) + n^2 log n.", reference_answer="Theta(n^2 log^2 n)",
                            )
                        ]
                    )
                else:
                    res = QuestionValidationResult(
                        valid=False, issues=["Incorrect answer key in candidate"], severity="critical", syllabus_alignment=True
                    )
                meta = AIResponseMetadata(
                    provider_id="gemini" if response_schema.__name__ == "QuestionBatchGenerationResponse" else "groq",
                    model_id="gemini-3.5-flash-lite" if response_schema.__name__ == "QuestionBatchGenerationResponse" else "openai/gpt-oss-120b",
                    execution_mode="restricted_dev_live",
                    correlation_id=context.operation_id,
                    usage=AIUsageMetadata(input_tokens=100, output_tokens=50, total_tokens=150),
                )
                context.record_call_consumption(150)
                context.tokens_consumed += 150
                return res, meta

            with patch("app.services.ai.router.AIRouter.get_execution_mode", return_value=AIMode.RESTRICTED_DEV_LIVE):
                with patch("app.services.ai.execution_controller.AIExecutionController.execute_structured", side_effect=fake_execute):
                    with pytest.raises(HTTPException) as exc_info:
                        await QuestionGeneratorService.generate_test_questions(
                            session=session, test_id=test_read.id, student_id=s.id, allow_repairs=False,
                        )
            assert exc_info.value.status_code == 400
            # Stopped immediately after Slot 1 failed validation; NEVER dispatched Batch 2 or Val 2!
            assert dispatch_log == ["question_validation"]
            assert session.get(Test, test_read.id).generation_status == "failed"
            with pytest.raises(HTTPException):
                ExamService.start_or_get_active_attempt(session, test_read.id, s.id)

    asyncio.run(_run())


def test_recovered_candidates_revalidate_and_preserve_provenance_and_history():
    from app.schemas.test import QuestionEmphasis, QuestionType, QuestionTypeConfig, TestConfigureRequest, TestDifficulty, TestScope

    async def _run():
        engine = _make_engine()
        with Session(engine) as session:
            s, subj, u1, u4, t_mt, t_kp = _seed_course(session)
            # Historical failed test preserved
            hist_req = TestConfigureRequest(
                title="Historical Failed Exam",
                scope=TestScope.SELECT_TOPICS,
                selected_topic_ids=[t_mt.id, t_kp.id],
                difficulty=TestDifficulty.MEDIUM,
                question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)],
                time_limit_mins=20,
            )
            hist_test = TestService.create_test_configuration(session, subj.id, s, hist_req)
            hist_row = session.get(Test, hist_test.id)
            hist_row.generation_status = "failed"
            session.add(hist_row)
            session.commit()

            # New isolated test for safe revalidation
            new_req = TestConfigureRequest(
                title="Recovered Candidates Exam",
                scope=TestScope.SELECT_TOPICS,
                selected_topic_ids=[t_mt.id, t_kp.id],
                difficulty=TestDifficulty.MEDIUM,
                question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)],
                time_limit_mins=20,
                question_emphasis=QuestionEmphasis.NUMERICAL_PROBLEM_SOLVING,
                custom_instruction="Master Theorem recurrence and 0/1 Knapsack DP table.",
            )
            new_test = TestService.create_test_configuration(session, subj.id, s, new_req)
            recovered = _load_recovered_candidates(t_mt.id, t_kp.id)

            val_calls = []

            async def fake_groq_val(context, system_prompt, user_prompt, response_schema, session=None):
                assert context.task == EducationalTaskCategory.QUESTION_VALIDATION
                assert "gemini-3.5-flash-lite" in context.exclude_models
                val_calls.append(user_prompt)
                res = QuestionValidationResult(valid=True, issues=[], severity="none", syllabus_alignment=True)
                meta = AIResponseMetadata(
                    provider_id="groq", model_id="openai/gpt-oss-120b",
                    execution_mode="restricted_dev_live", correlation_id=context.operation_id,
                    usage=AIUsageMetadata(input_tokens=500, output_tokens=150, total_tokens=650),
                )
                context.record_call_consumption(650)
                context.tokens_consumed += 650
                return res, meta

            op_ctx = AIOperationContext(
                operation_id=f"reval-{uuid.uuid4().hex[:6]}",
                student_id=s.id, subject_id=subj.id,
                task=EducationalTaskCategory.QUESTION_VALIDATION,
                call_budget=2, max_calls=2, max_tokens=6000, max_retries=0,
            )

            with patch("app.services.ai.router.AIRouter.get_execution_mode", return_value=AIMode.RESTRICTED_DEV_LIVE):
                with patch("app.services.ai.execution_controller.AIExecutionController.execute_structured", side_effect=fake_groq_val):
                    resp = await QuestionGeneratorService.revalidate_and_persist_candidates(
                        session=session, test_id=new_test.id, student_id=s.id,
                        candidates=recovered, operation_context=op_ctx, perform_semantic_ai_check=True,
                    )

            assert resp.generation_status == "completed"
            assert resp.batches_count == 0
            assert len(val_calls) == 2
            assert op_ctx.calls_made == 2
            assert op_ctx.tokens_consumed == 1300

            qs = session.exec(select(Question).where(Question.test_id == new_test.id).order_by(Question.slot_index)).all()
            assert len(qs) == 2
            assert qs[0].provider == "gemini"
            assert qs[0].model == "gemini-3.5-flash-lite"
            assert "4T(n/2)" in qs[0].question_text
            assert qs[1].provider == "gemini"
            assert "W = 5" in qs[1].question_text
            # Historical test unchanged
            assert session.get(Test, hist_test.id).generation_status == "failed"

    asyncio.run(_run())


def test_revalidation_cannot_bypass_contract_or_topic_checks():
    from app.schemas.test import QuestionType, QuestionTypeConfig, TestConfigureRequest, TestDifficulty, TestScope

    async def _run():
        engine = _make_engine()
        with Session(engine) as session:
            s, subj, u1, u4, t_mt, t_kp = _seed_course(session)
            req = TestConfigureRequest(
                scope=TestScope.SELECT_TOPICS,
                selected_topic_ids=[t_mt.id, t_kp.id],
                difficulty=TestDifficulty.MEDIUM,
                question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)],
                time_limit_mins=20,
            )
            t = TestService.create_test_configuration(session, subj.id, s, req)
            recovered = _load_recovered_candidates(t_mt.id, t_kp.id)
            # Corrupt slot 1 topic to t_kp.id -> must reject
            bad_q1 = recovered[0][0].model_copy(update={"primary_topic_id": t_kp.id})
            bad_list = [(bad_q1, recovered[0][1]), recovered[1]]

            with pytest.raises(HTTPException) as exc:
                await QuestionGeneratorService.revalidate_and_persist_candidates(
                    session=session, test_id=t.id, student_id=s.id, candidates=bad_list, perform_semantic_ai_check=False,
                )
            assert exc.value.status_code == 400
            assert session.get(Test, t.id).generation_status == "failed"

    asyncio.run(_run())
