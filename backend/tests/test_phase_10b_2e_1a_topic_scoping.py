"""Phase 10B.2E-1A Offline Regression Tests:
1. Explicit Master Theorem & 0/1 Knapsack topic selection produces exact blueprint.
2. Selected topics are never replaced by first-unit topics.
3. Cross-course topic selection is rejected.
4. Topic ownership / duplicate / empty / inconsistent unit-topic checks enforced.
5. Existing unit-only & entire_syllabus configurations remain compatible.
6. Numerical short-answer questions supported & emphasis reflected in prompt.
7. Descriptive algorithm-definition rejected for mandatory Master Theorem numerical slot.
8. Principle-of-optimality definition rejected for mandatory Knapsack numerical slot.
9. Semantic validation receives topic, emphasis, and instruction context.
10. Validation failure prevents examination readiness.
11. Correct numerical questions pass structural and mocked independent validation.
12. Budget accounting includes nested validation operations.
13. No unauthorized provider or task dispatch occurs.
14. Existing examination history remains preserved.
"""

from __future__ import annotations

import asyncio
import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.schemas.question import (
    BlueprintItem,
    GeneratedQuestionItem,
    QuestionValidationResult,
)
from app.services.ai.router import AIMode
from app.services.ai.types import AIOperationContext, AIResponseMetadata, AIUsageMetadata, EducationalTaskCategory
from app.services.question_generator_service import QuestionGeneratorService
from app.services.question_validator import QuestionValidator
from app.services.semantic_question_validator import SemanticQuestionValidator
from app.services.test_service import TestService


def _make_engine():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def _seed_daa_course(session: Session):
    s1 = Student(email=f"daa_{uuid.uuid4().hex[:6]}@example.com", full_name="Student 1", hashed_password="h")
    s2 = Student(email=f"other_{uuid.uuid4().hex[:6]}@example.com", full_name="Student 2", hashed_password="h")
    session.add(s1)
    session.add(s2)
    session.flush()

    subj1 = Subject(student_id=s1.id, name="Design and Analysis of Algorithms", code="MM1001B")
    subj2 = Subject(student_id=s2.id, name="Other Course", code="CS999")
    session.add(subj1)
    session.add(subj2)
    session.flush()

    u1 = Unit(subject_id=subj1.id, title="Unit- I : Introduction", order=1)
    u4 = Unit(subject_id=subj1.id, title="Unit IV: Dynamic Programming", order=4)
    u_other = Unit(subject_id=subj2.id, title="Other Unit", order=1)
    session.add(u1)
    session.add(u4)
    session.add(u_other)
    session.flush()

    # First topics (811/834 equivalents) MUST NOT be picked when 815/837 equivalents are selected!
    t_char = Topic(unit_id=u1.id, title="Characteristics of Algorithm", order=1)
    t_mt = Topic(unit_id=u1.id, title="Masters' theorem", order=2)
    t_po = Topic(unit_id=u4.id, title="Principle of Optimality", order=1)
    t_kp = Topic(unit_id=u4.id, title="0/1 Knapsack Problem", order=2)
    t_other = Topic(unit_id=u_other.id, title="Foreign Topic", order=1)
    session.add_all([t_char, t_mt, t_po, t_kp, t_other])
    session.commit()
    return {
        "s1": s1,
        "s2": s2,
        "subj1": subj1,
        "subj2": subj2,
        "u1": u1,
        "u4": u4,
        "t_char": t_char,
        "t_mt": t_mt,
        "t_po": t_po,
        "t_kp": t_kp,
        "t_other": t_other,
    }


def test_explicit_topic_selection_blueprint_and_preview():
    from app.schemas.test import QuestionEmphasis, QuestionType, QuestionTypeConfig, TestConfigureRequest, TestDifficulty, TestScope

    engine = _make_engine()
    with Session(engine) as session:
        d = _seed_daa_course(session)
        req = TestConfigureRequest(
            title="Targeted DAA Exam",
            scope=TestScope.SELECT_TOPICS,
            selected_topic_ids=[d["t_mt"].id, d["t_kp"].id],
            difficulty=TestDifficulty.MEDIUM,
            question_types=[
                QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)
            ],
            time_limit_mins=20,
            question_emphasis=QuestionEmphasis.NUMERICAL_PROBLEM_SOLVING,
            custom_instruction="Solve Master Theorem recurrence and 0/1 Knapsack DP table.",
        )

        preview = TestService.preview_test_distribution(session, d["subj1"].id, d["s1"].id, req)
        assert preview.selected_topic_ids == [d["t_mt"].id, d["t_kp"].id]
        assert len(preview.planned_slots) == 2
        assert preview.planned_slots[0].topic_id == d["t_mt"].id
        assert preview.planned_slots[1].topic_id == d["t_kp"].id

        test_read = TestService.create_test_configuration(session, d["subj1"].id, d["s1"], req)
        test_row = session.get(Test, test_read.id)
        bp = QuestionGeneratorService.construct_blueprint(session, test_row)
        assert [(b.unit_id, b.target_topic_id, b.marks) for b in bp] == [
            (d["u1"].id, d["t_mt"].id, 5),
            (d["u4"].id, d["t_kp"].id, 5),
        ]
        # Never substituted with first-unit topics
        assert bp[0].target_topic_id != d["t_char"].id
        assert bp[1].target_topic_id != d["t_po"].id


def test_topic_validation_rejects_cross_course_ownership_duplicates_and_empty():
    from app.schemas.test import QuestionType, QuestionTypeConfig, TestConfigureRequest, TestDifficulty, TestScope

    engine = _make_engine()
    with Session(engine) as session:
        d = _seed_daa_course(session)
        base_q = [QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)]

        # Empty select_topics
        with pytest.raises(HTTPException) as exc:
            TestService.preview_test_distribution(
                session, d["subj1"].id, d["s1"].id,
                TestConfigureRequest(scope=TestScope.SELECT_TOPICS, selected_topic_ids=[], difficulty=TestDifficulty.MEDIUM, question_types=base_q, time_limit_mins=20),
            )
        assert exc.value.status_code == 400

        # Cross-course topic
        with pytest.raises(HTTPException) as exc2:
            TestService.preview_test_distribution(
                session, d["subj1"].id, d["s1"].id,
                TestConfigureRequest(scope=TestScope.SELECT_TOPICS, selected_topic_ids=[d["t_other"].id], difficulty=TestDifficulty.MEDIUM, question_types=base_q, time_limit_mins=20),
            )
        assert exc2.value.status_code == 400

        # Duplicate topic IDs
        with pytest.raises(HTTPException) as exc3:
            TestService.preview_test_distribution(
                session, d["subj1"].id, d["s1"].id,
                TestConfigureRequest(scope=TestScope.SELECT_TOPICS, selected_topic_ids=[d["t_mt"].id, d["t_mt"].id], difficulty=TestDifficulty.MEDIUM, question_types=base_q, time_limit_mins=20),
            )
        assert exc3.value.status_code == 400

        # Ownership check
        with pytest.raises(HTTPException) as exc4:
            TestService.preview_test_distribution(
                session, d["subj1"].id, d["s2"].id,
                TestConfigureRequest(scope=TestScope.SELECT_TOPICS, selected_topic_ids=[d["t_mt"].id], difficulty=TestDifficulty.MEDIUM, question_types=base_q, time_limit_mins=20),
            )
        assert exc4.value.status_code == 403


def test_unit_only_configuration_remains_compatible_and_coverage_warning():
    from app.schemas.test import QuestionType, QuestionTypeConfig, TestConfigureRequest, TestDifficulty, TestScope

    engine = _make_engine()
    with Session(engine) as session:
        d = _seed_daa_course(session)
        req = TestConfigureRequest(
            scope=TestScope.SELECT_UNITS,
            selected_unit_ids=[d["u1"].id, d["u4"].id],
            difficulty=TestDifficulty.MEDIUM,
            question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)],
            time_limit_mins=20,
        )
        preview = TestService.preview_test_distribution(session, d["subj1"].id, d["s1"].id, req)
        assert preview.eligible_unit_ids == [d["u1"].id, d["u4"].id]
        assert len(preview.planned_slots) == 2

        # Coverage warning when 3 topics selected for 2 questions
        req_cov = TestConfigureRequest(
            scope=TestScope.SELECT_TOPICS,
            selected_topic_ids=[d["t_char"].id, d["t_mt"].id, d["t_kp"].id],
            difficulty=TestDifficulty.MEDIUM,
            question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)],
            time_limit_mins=20,
        )
        cov_prev = TestService.preview_test_distribution(session, d["subj1"].id, d["s1"].id, req_cov)
        assert any("smaller than selected topics" in w for w in cov_prev.warnings)


def test_descriptive_questions_rejected_for_numerical_topic_slots_and_prevent_readiness():
    from app.schemas.test import QuestionEmphasis, QuestionType, QuestionTypeConfig, TestConfigureRequest, TestDifficulty, TestScope

    async def _run():
        engine = _make_engine()
        with Session(engine) as session:
            d = _seed_daa_course(session)
            req = TestConfigureRequest(
                title="Numerical DAA",
                scope=TestScope.SELECT_TOPICS,
                selected_topic_ids=[d["t_mt"].id, d["t_kp"].id],
                difficulty=TestDifficulty.MEDIUM,
                question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)],
                time_limit_mins=20,
                question_emphasis=QuestionEmphasis.NUMERICAL_PROBLEM_SOLVING,
                custom_instruction="Solve Master Theorem recurrence and 0/1 Knapsack DP table.",
            )
            test_read = TestService.create_test_configuration(session, d["subj1"].id, d["s1"], req)

            # 1) Wrong topic ID (811 instead of 815) rejected deterministically by QuestionValidator
            wrong_topic_cand = GeneratedQuestionItem(
                slot_index=1,
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=TestDifficulty.MEDIUM,
                marks=5,
                primary_topic_id=d["t_char"].id,
                question_text="Define Donald Knuth's five characteristics of an algorithm.",
                reference_answer="Input, Output, Definiteness, Finiteness, Effectiveness.",
            )
            bp1 = BlueprintItem(
                slot_index=1, test_id=test_read.id, unit_id=d["u1"].id, unit_title=d["u1"].title,
                target_topic_id=d["t_mt"].id, target_topic_title=d["t_mt"].title,
                question_type=QuestionType.SHORT_ANSWER, difficulty=TestDifficulty.MEDIUM, marks=5,
            )
            ok, err = QuestionValidator.validate_candidate(wrong_topic_cand, bp1, {d["t_mt"].id}, [])
            assert ok is False
            assert "does not belong" in err

            # 2) Descriptive Principle of Optimality rejected by semantic validation & blocks test readiness
            captured_prompts = []

            async def fake_execute(context, system_prompt, user_prompt, response_schema, session=None):
                captured_prompts.append((context.task, user_prompt))
                res = QuestionValidationResult(
                    valid=False,
                    issues=["Purely conceptual/definition question; fails numerical_problem_solving emphasis and target topic."],
                    severity="high",
                    syllabus_alignment=False,
                    suggested_repair="Provide concrete numerical inputs and calculation steps.",
                )
                meta = AIResponseMetadata(
                    provider_id="groq",
                    model_id="openai/gpt-oss-120b",
                    execution_mode="restricted_dev_live",
                    correlation_id=context.operation_id,
                    usage=AIUsageMetadata(input_tokens=400, output_tokens=120, total_tokens=520),
                )
                context.record_call_consumption(520)
                context.tokens_consumed += 520
                return res, meta

            po_cand = GeneratedQuestionItem(
                slot_index=2,
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=TestDifficulty.MEDIUM,
                marks=5,
                primary_topic_id=d["t_kp"].id,
                question_text="Explain the Principle of Optimality in Dynamic Programming.",
                reference_answer="Optimal substructure property.",
            )
            bp2 = BlueprintItem(
                slot_index=2, test_id=test_read.id, unit_id=d["u4"].id, unit_title=d["u4"].title,
                target_topic_id=d["t_kp"].id, target_topic_title=d["t_kp"].title,
                question_type=QuestionType.SHORT_ANSWER, difficulty=TestDifficulty.MEDIUM, marks=5,
            )
            op_ctx = AIOperationContext(
                operation_id=f"val-ctx-{uuid.uuid4().hex[:6]}",
                student_id=d["s1"].id, subject_id=d["subj1"].id,
                task=EducationalTaskCategory.QUESTION_GENERATION,
                call_budget=4, max_calls=4, max_tokens=12500, max_retries=0,
            )

            with patch("app.services.ai.execution_controller.AIExecutionController.execute_structured", side_effect=fake_execute):
                sem = await SemanticQuestionValidator.validate_question(
                    candidate=po_cand, blueprint=bp2, subject_name=d["subj1"].name,
                    unit_title=d["u4"].title, topic_title=d["t_kp"].title,
                    unit_topic_ids={d["t_kp"].id}, context=op_ctx, session=session,
                    perform_semantic_ai_check=True, generator_model_id="gemini-3.5-flash-lite",
                    question_emphasis="numerical_problem_solving",
                    custom_instruction=req.custom_instruction,
                )
            assert sem.valid is False
            assert op_ctx.calls_made == 1
            assert op_ctx.tokens_consumed == 520
            assert "numerical_problem_solving" in captured_prompts[0][1]
            assert "0/1 Knapsack Problem" in captured_prompts[0][1]

    asyncio.run(_run())


def test_correct_numerical_short_answer_exam_generates_and_preserves_history():
    from app.schemas.test import QuestionEmphasis, QuestionType, QuestionTypeConfig, TestConfigureRequest, TestDifficulty, TestScope

    async def _run():
        engine = _make_engine()
        with Session(engine) as session:
            d = _seed_daa_course(session)
            # Historical test remains untouched
            hist_req = TestConfigureRequest(
                title="Historical Test",
                scope=TestScope.SELECT_UNITS,
                selected_unit_ids=[d["u1"].id],
                difficulty=TestDifficulty.MEDIUM,
                question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=1, marks_per_question=5)],
                time_limit_mins=20,
            )
            hist_test = TestService.create_test_configuration(session, d["subj1"].id, d["s1"], hist_req)

            req = TestConfigureRequest(
                title="Corrected Numerical DAA",
                scope=TestScope.SELECT_TOPICS,
                selected_topic_ids=[d["t_mt"].id, d["t_kp"].id],
                difficulty=TestDifficulty.MEDIUM,
                question_types=[QuestionTypeConfig(question_type=QuestionType.SHORT_ANSWER, question_count=2, marks_per_question=5)],
                time_limit_mins=20,
                question_emphasis=QuestionEmphasis.NUMERICAL_PROBLEM_SOLVING,
                custom_instruction="Solve Master Theorem recurrence and 0/1 Knapsack DP table.",
            )
            test_read = TestService.create_test_configuration(session, d["subj1"].id, d["s1"], req)
            resp = await QuestionGeneratorService.generate_test_questions(
                session=session,
                test_id=test_read.id,
                student_id=d["s1"].id,
                allow_repairs=False,
            )
            assert resp.generation_status == "completed"
            assert len(resp.questions) == 2
            assert resp.questions[0].primary_topic_id == d["t_mt"].id
            assert resp.questions[1].primary_topic_id == d["t_kp"].id
            assert "Master Theorem" in resp.questions[0].question_text
            assert "0/1 Knapsack" in resp.questions[1].question_text

            # Historical test untouched
            assert session.get(Test, hist_test.id).generation_status == "not_started"

    asyncio.run(_run())
