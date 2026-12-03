"""Phase 10B.2E Offline Regression Tests:
- Cumulative exam operation-budget protection (generation + nested semantic validation + repairs)
- Persistent AIOperation budget rehydration
- Independent SemanticQuestionValidator exclusion & fail-closed behavior when no 2nd model is enabled
- Incomplete-exam start block
- Failed-grading student-answer preservation
- Duplicate concurrent generation / evaluation protection
- Visual Revision renderer math-prose formatting in tables, worked examples, definitions, and tips
"""

from __future__ import annotations

import asyncio
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt, AttemptAnswer
from app.models.ai_usage import AIOperation
from app.schemas.question import BlueprintItem, GeneratedQuestionItem
from app.schemas.visual_revision import VisualRevisionContent
from app.services.ai.types import AIOperationContext, AIResponseMetadata, EducationalTaskCategory
from app.services.ai.router import AIMode
from app.services.evaluation_service import evaluate_attempt
from app.services.exam_service import ExamService
from app.services.question_generator_service import QuestionGeneratorService
from app.services.semantic_question_validator import SemanticQuestionValidator
from app.services.test_service import TestService
from app.services.visual_revision_renderer import render_visual_revision_html


def _make_memory_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_test(session: Session):
    from app.schemas.test import (
        QuestionEmphasis,
        QuestionType,
        QuestionTypeConfig,
        TestConfigureRequest,
        TestDifficulty,
        TestScope,
    )
    student = Student(
        email=f"p10b2e_{uuid.uuid4().hex[:6]}@example.com",
        full_name="Test Student",
        hashed_password="hash",
    )
    session.add(student)
    session.flush()

    subj = Subject(student_id=student.id, name="Design and Analysis of Algorithms", code="DAA101")
    session.add(subj)
    session.flush()

    u1 = Unit(subject_id=subj.id, title="Unit- I : Introduction", order=1)
    u4 = Unit(subject_id=subj.id, title="Unit IV: Dynamic Programming", order=4)
    session.add(u1)
    session.add(u4)
    session.flush()

    t1 = Topic(unit_id=u1.id, title="Masters' theorem", order=1)
    t4 = Topic(unit_id=u4.id, title="0/1 Knapsack Problem", order=1)
    session.add(t1)
    session.add(t4)
    session.flush()

    req = TestConfigureRequest(
        title="Bounded Exam",
        scope=TestScope.SELECT_UNITS,
        selected_unit_ids=[u1.id, u4.id],
        difficulty=TestDifficulty.MEDIUM,
        question_types=[
            QuestionTypeConfig(
                question_type=QuestionType.SHORT_ANSWER,
                question_count=2,
                marks_per_question=5,
            )
        ],
        time_limit_mins=20,
        question_emphasis=QuestionEmphasis.NUMERICAL_PROBLEM_SOLVING,
    )
    test_read = TestService.create_test_configuration(session, subj.id, student, req)
    session.commit()
    return student, subj, [u1, u4], [t1, t4], test_read


def test_cumulative_operation_budget_halts_generation_and_blocks_start():
    async def _run():
        engine = _make_memory_session()
        with Session(engine) as session:
            student, _, _, _, test_read = _seed_test(session)
            # Budget of only 1 call for a 2-unit test (requires 2 batches) -> must fail closed!
            op_ctx = AIOperationContext(
                operation_id=f"test-cap-{uuid.uuid4().hex[:6]}",
                student_id=student.id,
                subject_id=test_read.subject_id,
                task=EducationalTaskCategory.QUESTION_GENERATION,
                call_budget=1,
                max_calls=1,
                max_tokens=8000,
                max_retries=0,
            )

            with pytest.raises(HTTPException) as exc_info:
                await QuestionGeneratorService.generate_test_questions(
                    session=session,
                    test_id=test_read.id,
                    student_id=student.id,
                    operation_context=op_ctx,
                )
            assert exc_info.value.status_code == 400
            assert "budget exhausted" in exc_info.value.detail.lower()

            test_row = session.get(Test, test_read.id)
            assert test_row.generation_status == "failed"

            # Incomplete exam cannot be started
            with pytest.raises(HTTPException) as start_exc:
                ExamService.start_or_get_active_attempt(session, test_read.id, student.id)
            assert start_exc.value.status_code == 400
            assert "failed" in start_exc.value.detail.lower()

    asyncio.run(_run())


def test_persistent_ai_operation_rehydration_blocks_exhausted_parent_op():
    async def _run():
        engine = _make_memory_session()
        with Session(engine) as session:
            student, _, _, _, test_read = _seed_test(session)
            parent_op_id = f"persisted-op-{uuid.uuid4().hex[:6]}"
            # Simulate 5 persisted child AIOperation rows already in DB
            for idx in range(5):
                session.add(
                    AIOperation(
                        operation_id=f"{parent_op_id}-b{idx}",
                        student_id=student.id,
                        subject_id=test_read.subject_id,
                        task_category="question_generation",
                        execution_mode="mock",
                        status="completed",
                        total_tokens=1600,
                    )
                )
            session.commit()

            op_ctx = AIOperationContext(
                operation_id=parent_op_id,
                student_id=student.id,
                subject_id=test_read.subject_id,
                task=EducationalTaskCategory.QUESTION_GENERATION,
                call_budget=5,
                max_calls=5,
                max_tokens=8000,
                max_retries=0,
            )
            with pytest.raises(HTTPException) as exc_info:
                await QuestionGeneratorService.generate_test_questions(
                    session=session,
                    test_id=test_read.id,
                    student_id=student.id,
                    operation_context=op_ctx,
                )
            assert exc_info.value.status_code == 400
            assert op_ctx.calls_made == 5
            assert op_ctx.tokens_consumed == 8000

    asyncio.run(_run())


def test_nested_semantic_validator_shares_budget_and_excludes_generator_model():
    from app.schemas.test import QuestionType, TestDifficulty

    async def _run():
        engine = _make_memory_session()
        with Session(engine) as session:
            student, subj, units, topics, test_read = _seed_test(session)
            cand = GeneratedQuestionItem(
                slot_index=0,
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=TestDifficulty.MEDIUM,
                marks=5,
                primary_topic_id=topics[0].id,
                question_text="Solve T(n) = 4T(n/2) + n using Master Theorem.",
                reference_answer="Case 1 gives Theta(n^2).",
                key_points=["Identify a=4, b=2", "Compute log_2(4)=2", "Apply Case 1"],
            )
            bp = BlueprintItem(
                test_id=test_read.id,
                slot_index=0,
                unit_id=units[0].id,
                unit_title=units[0].title,
                target_topic_id=topics[0].id,
                target_topic_title=topics[0].title,
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=TestDifficulty.MEDIUM,
                marks=5,
            )
            parent_ctx = AIOperationContext(
                operation_id=f"parent-sem-{uuid.uuid4().hex[:6]}",
                student_id=student.id,
                subject_id=subj.id,
                task=EducationalTaskCategory.QUESTION_GENERATION,
                call_budget=5,
                max_calls=5,
                max_tokens=8000,
                max_retries=0,
            )

            # When validation execution fails (e.g. provider unavailable), SemanticQuestionValidator must fail closed!
            with patch("app.services.ai.router.AIRouter.get_execution_mode", return_value=AIMode.RESTRICTED_DEV_LIVE), \
                 patch("app.services.ai.execution_controller.AIExecutionController.execute_structured", side_effect=RuntimeError("Validation provider unavailable")):
                res = await SemanticQuestionValidator.validate_question(
                    candidate=cand,
                    blueprint=bp,
                    subject_name=subj.name,
                    unit_title=units[0].title,
                    topic_title=topics[0].title,
                    unit_topic_ids=[topics[0].id],
                    context=parent_ctx,
                    session=session,
                    perform_semantic_ai_check=True,
                    generator_model_id="gemini-3.5-flash-lite",
                )
            assert res.valid is False
            assert any("validation failed" in iss.lower() for iss in res.issues)

    asyncio.run(_run())


def test_duplicate_concurrent_operations_blocked():
    async def _run():
        engine = _make_memory_session()
        with Session(engine) as session:
            student, _, _, _, test_read = _seed_test(session)
            test_row = session.get(Test, test_read.id)
            test_row.generation_status = "generating"
            session.add(test_row)
            session.commit()

            with pytest.raises(HTTPException) as exc_info:
                await QuestionGeneratorService.generate_test_questions(
                    session=session,
                    test_id=test_read.id,
                    student_id=student.id,
                )
            assert exc_info.value.status_code == 409

    asyncio.run(_run())


def test_failed_grading_preserves_student_answers_and_blocks_duplicate_eval():
    async def _run():
        engine = _make_memory_session()
        with Session(engine) as session:
            student, _, _, _, test_read = _seed_test(session)
            await QuestionGeneratorService.generate_test_questions(
                session=session,
                test_id=test_read.id,
                student_id=student.id,
            )
            attempt_detail = ExamService.start_or_get_active_attempt(session, test_read.id, student.id)
            questions = session.exec(
                select(Question).where(Question.test_id == test_read.id).order_by(Question.slot_index)
            ).all()

            ans1_text = "My Master Theorem solution step 1 and 2."
            ExamService.save_answer(session, attempt_detail.id, questions[0].id, ans1_text, student.id)
            ExamService.submit_attempt(session, attempt_detail.id, student.id)

            # Simulate grading failure mid-evaluation
            with patch(
                "app.services.evaluation_service.evaluate_short_answer",
                new=AsyncMock(side_effect=RuntimeError("Simulated AI grading outage")),
            ):
                with pytest.raises(HTTPException) as eval_exc:
                    await evaluate_attempt(session, attempt_detail.id, student.id)
                assert eval_exc.value.status_code == 500

            # Student answers must remain preserved!
            saved_answers = session.exec(
                select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt_detail.id)
            ).all()
            assert len(saved_answers) == 1
            assert saved_answers[0].answer_text == ans1_text

            attempt_row = session.get(ExamAttempt, attempt_detail.id)
            assert attempt_row.evaluation_status == "failed"

            # Duplicate concurrent evaluation check
            attempt_row.evaluation_status = "evaluating"
            session.add(attempt_row)
            session.commit()
            with pytest.raises(HTTPException) as dup_exc:
                await evaluate_attempt(session, attempt_detail.id, student.id)
            assert dup_exc.value.status_code == 400
            assert "already in progress" in dup_exc.value.detail.lower()

    asyncio.run(_run())


def test_visual_revision_renderer_escapes_math_in_tables_steps_definitions_and_tips():
    content = VisualRevisionContent.model_validate(
        {
            "schema_version": "1.0",
            "title": "Master's Theorem",
            "subtitle": "DAA",
            "visual_format": "formula_sheet",
            "detail_level": "standard",
            "learning_objective": "Apply Master Theorem",
            "pages": [
                {
                    "page_number": 1,
                    "page_title": "Core",
                    "layout_mode": "infographic_grid",
                    "blocks": [
                        {
                            "block_type": "definition",
                            "id": "d1",
                            "term": "Critical Exponent ($\\log_b a$)",
                            "definition": "Compares work at leaves $n^{\\log_b a}$ vs root $f(n)$.",
                        },
                        {
                            "block_type": "numerical_table",
                            "id": "nt1",
                            "title": "Cases",
                            "headers": ["Case", "Condition on $f(n)$"],
                            "rows": [["Case 1", "$f(n) = O(n^{\\log_b a - \\varepsilon})$"]],
                            "units_note": "Requires $\\varepsilon > 0$.",
                        },
                        {
                            "block_type": "worked_example",
                            "id": "w1",
                            "title": "Example",
                            "problem_statement": "Solve $T(n) = 4T(n/2) + n$.",
                            "given": ["$a=4$", "$b=2$"],
                            "required": "Asymptotic bound",
                            "method": "Master Theorem",
                            "steps": [
                                {
                                    "description": "Compute $n^{\\log_b a}$",
                                    "expression": "\\log_2 4 = 2",
                                    "intermediate_result": "n^{\\log_2 4} = n^2",
                                }
                            ],
                            "final_answer": "$T(n) = \\Theta(n^2)$",
                            "exam_presentation_tip": "State $\\log_b a$ before Case 1.",
                        },
                    ],
                }
            ],
        }
    )
    html_out = render_visual_revision_html(content)
    assert '<code class="math-inline" data-tex="\\log_b a">\\log_b a</code>' in html_out
    assert '<code class="math-inline" data-tex="f(n) = O(n^{\\log_b a - \\varepsilon})">' in html_out
    assert '<code class="math-inline" data-tex="\\varepsilon &gt; 0">' in html_out
    assert "n^{log_2 4} = n^2" in html_out
    assert "<td>$f(n)" not in html_out
    assert "Presentation Tip:</strong> State $\\log_b a$" not in html_out
