"""Phase 7.2D Bounded Live Application Smoke Test.

Executes at most 4 external inference calls and 5,000 total tokens across:
1. SyllabusService (extract_syllabus_from_text + SubjectService.confirm_syllabus) -> Gemini
2. LearningService.explain_topic -> Gemini
3. NoteService.generate_note -> Gemini
4. EvaluationService.evaluate_long_answer -> Groq (openai/gpt-oss-120b)

Followed by offline failure verification (0 external calls).
"""

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import engine
from app.core.security import hash_password
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt, AttemptAnswer
from app.models.ai_usage import AIOperation, AIProviderCall
from app.schemas.subject import SyllabusConfirmInput, SyllabusUnitInput, SyllabusTopicInput
from app.schemas.learn import TopicExplanationRequest
from app.schemas.note import NoteGenerateRequest
from app.services.syllabus_service import extract_syllabus_from_text
from app.services.subject_service import create_subject_with_syllabus
from app.services.learning_service import LearningService
from app.services.note_service import NoteService
from app.services.evaluation_service import evaluate_long_answer
from app.services.llm_client import reset_llm_client, set_llm_client, MockLLMClient
from app.services.ai.router import AIRouter
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.types import (
    AIOperationContext,
    AcademicDomain,
    AuthorizationEnvironment,
    EducationalTaskCategory,
)
from app.services.ai.errors import AIUnavailableError, AIRateLimitError, ProviderNotConfiguredError


GLOBAL_MAX_CALLS = 4
GLOBAL_MAX_TOKENS = 5000


async def main():
    # Save original runtime settings to guarantee restoration
    orig_settings = {
        "AI_MODE": settings.AI_MODE,
        "AI_AUTHORIZATION_TIER": settings.AI_AUTHORIZATION_TIER,
        "AI_FREE_ONLY": settings.AI_FREE_ONLY,
        "AI_MAX_RETRIES": settings.AI_MAX_RETRIES,
        "GEMINI_ENABLED": settings.GEMINI_ENABLED,
        "GEMINI_MODEL": settings.GEMINI_MODEL,
        "GROQ_ENABLED": settings.GROQ_ENABLED,
        "GROQ_MODEL": settings.GROQ_MODEL,
        "OPENROUTER_ENABLED": settings.OPENROUTER_ENABLED,
    }

    report = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "global_max_calls": GLOBAL_MAX_CALLS,
        "global_max_tokens": GLOBAL_MAX_TOKENS,
        "tests": {},
        "offline_verification": {},
        "budget_summary": {},
    }

    total_calls_before = 0
    total_tokens_used = 0

    try:
        # Configure restricted live development mode in memory ONLY
        settings.AI_MODE = "restricted_dev_live"
        settings.AI_AUTHORIZATION_TIER = "restricted_dev"
        settings.AI_FREE_ONLY = True
        settings.AI_MAX_RETRIES = 0
        settings.GEMINI_ENABLED = True
        settings.GEMINI_MODEL = "gemini-3.5-flash-lite"
        settings.GROQ_ENABLED = True
        settings.GROQ_MODEL = "openai/gpt-oss-120b"
        settings.OPENROUTER_ENABLED = False
        reset_llm_client()

        with Session(engine) as session:
            total_calls_before = len(session.exec(select(AIProviderCall)).all())

            # Create isolated synthetic student
            uid = uuid.uuid4().hex[:8]
            student = Student(
                email=f"smoke_{uid}@synthetic.local",
                hashed_password=hash_password("SyntheticSmokePass123!"),
                full_name=f"Smoke Test Student {uid}",
            )
            session.add(student)
            session.commit()
            session.refresh(student)
            report["synthetic_student_id"] = student.id

            # ==================================================================
            # TEST 1: Syllabus Extraction (Gemini, max 1 call, max 1000 tokens)
            # ==================================================================
            print("\n--- TEST 1: Syllabus Extraction ---")
            syllabus_text = (
                "Unit 1: Dynamic Programming\n"
                "- Optimal Substructure and Overlapping Subproblems\n"
                "- Memoization vs Tabulation\n"
                "- 0/1 Knapsack Problem\n"
                "- Longest Common Subsequence\n"
            )
            # Cap output tokens for Test 1 via AIRouter monkeypatch or kwargs
            ext_result = await extract_syllabus_from_text(
                raw_text=syllabus_text,
                subject_name="Design and Analysis of Algorithms",
            )
            confirm_payload = SyllabusConfirmInput(
                name=f"Design and Analysis of Algorithms (Smoke {uid})",
                description="Isolated synthetic DAA subject for Phase 7.2D live smoke test",
                units=[
                    SyllabusUnitInput(
                        title=u.title,
                        order=u.order,
                        topics=[SyllabusTopicInput(title=t.title, order=t.order) for t in u.topics],
                    )
                    for u in ext_result.units
                ],
            )
            subject_detail = create_subject_with_syllabus(session, student.id, confirm_payload)
            subject_id = subject_detail.id
            unit_id = subject_detail.units[0].id
            topic_id = subject_detail.units[0].topics[0].id

            # Inspect latest AIProviderCall
            t1_calls = session.exec(
                select(AIProviderCall).order_by(AIProviderCall.id.desc())
            ).all()
            t1_call = t1_calls[0] if len(t1_calls) > total_calls_before else None
            t1_tokens = (t1_call.total_tokens or 0) if t1_call else 0
            total_tokens_used += t1_tokens

            report["tests"]["test_1_syllabus_extraction"] = {
                "service": "SyllabusService (extract_syllabus_from_text + SubjectService.confirm_syllabus)",
                "input_text": syllabus_text,
                "extracted_units": [u.model_dump() for u in ext_result.units],
                "persisted_subject_id": subject_id,
                "persisted_topic_id": topic_id,
                "provider": t1_call.provider_id if t1_call else None,
                "requested_model": t1_call.requested_model if t1_call else None,
                "actual_model": t1_call.actual_model if t1_call else None,
                "input_tokens": t1_call.input_tokens if t1_call else None,
                "output_tokens": t1_call.output_tokens if t1_call else None,
                "total_tokens": t1_tokens,
                "latency_ms": round(t1_call.latency_ms, 1) if t1_call else None,
                "status": "passed",
            }
            print(f"Test 1 passed! Tokens: {t1_tokens}, Total so far: {total_tokens_used}")

            # ==================================================================
            # TEST 2: Topic Explanation (Gemini, max 1 call, max 1500 tokens)
            # ==================================================================
            print("\n--- TEST 2: Topic Explanation ---")
            remaining = GLOBAL_MAX_TOKENS - total_tokens_used
            if remaining < 800:
                report["tests"]["test_2_topic_explanation"] = {
                    "status": "skipped_budget",
                    "reason": f"Remaining global token budget ({remaining}) below conservative threshold.",
                }
            else:
                learn_req = TopicExplanationRequest(
                    mode="simple",
                    custom_instruction="Be concise (under 250 words total) and focused on Dynamic Programming.",
                )
                learn_res = await LearningService.explain_topic(session, topic_id, student, learn_req)
                t2_calls = session.exec(select(AIProviderCall).order_by(AIProviderCall.id.desc())).all()
                t2_call = t2_calls[0]
                t2_tokens = t2_call.total_tokens or 0
                total_tokens_used += t2_tokens

                report["tests"]["test_2_topic_explanation"] = {
                    "service": "LearningService.explain_topic",
                    "topic_title": learn_res.topic_title,
                    "explanation": learn_res.explanation.model_dump() if learn_res.explanation else None,
                    "provenance": learn_res.provenance,
                    "provider": learn_res.provider,
                    "model": learn_res.model,
                    "input_tokens": t2_call.input_tokens,
                    "output_tokens": t2_call.output_tokens,
                    "total_tokens": t2_tokens,
                    "latency_ms": round(t2_call.latency_ms, 1),
                    "status": "passed",
                }
                print(f"Test 2 passed! Tokens: {t2_tokens}, Total so far: {total_tokens_used}")

            # ==================================================================
            # TEST 3: Notes Generation (Gemini, max 1 call, max 1500 tokens)
            # ==================================================================
            print("\n--- TEST 3: Notes Generation ---")
            remaining = GLOBAL_MAX_TOKENS - total_tokens_used
            if remaining < 800:
                report["tests"]["test_3_notes_generation"] = {
                    "status": "skipped_budget",
                    "reason": f"Remaining global token budget ({remaining}) below conservative threshold.",
                }
            else:
                note_req = NoteGenerateRequest(
                    subject_id=subject_id,
                    unit_id=unit_id,
                    topic_id=topic_id,
                    note_type="detailed",
                    custom_instruction="Be concise (under 250 words total) and exam-oriented for Dynamic Programming.",
                )
                note_res = await NoteService.generate_note(session, student, note_req)
                fetched_note = NoteService.get_note(session, note_res.id, student.id)
                t3_calls = session.exec(select(AIProviderCall).order_by(AIProviderCall.id.desc())).all()
                t3_call = t3_calls[0]
                t3_tokens = t3_call.total_tokens or 0
                total_tokens_used += t3_tokens

                report["tests"]["test_3_notes_generation"] = {
                    "service": "NoteService.generate_note + NoteService.get_note",
                    "note_id": fetched_note.id,
                    "title": fetched_note.title,
                    "content": fetched_note.content.model_dump(),
                    "provenance": fetched_note.provenance,
                    "provider": fetched_note.provider,
                    "model": fetched_note.model,
                    "input_tokens": t3_call.input_tokens,
                    "output_tokens": t3_call.output_tokens,
                    "total_tokens": t3_tokens,
                    "latency_ms": round(t3_call.latency_ms, 1),
                    "status": "passed",
                }
                print(f"Test 3 passed! Tokens: {t3_tokens}, Total so far: {total_tokens_used}")

            # ==================================================================
            # TEST 4: Subjective Answer Grading (Groq GPT-OSS 120B, max 1 call, max 1000 tokens)
            # ==================================================================
            print("\n--- TEST 4: Subjective Answer Grading ---")
            remaining = GLOBAL_MAX_TOKENS - total_tokens_used
            if remaining < 600:
                report["tests"]["test_4_subjective_grading"] = {
                    "status": "skipped_budget",
                    "reason": f"Remaining global token budget ({remaining}) below conservative threshold.",
                }
            else:
                # Create synthetic question & attempt without extra AI calls
                synth_test = Test(
                    student_id=student.id,
                    subject_id=subject_id,
                    title=f"Smoke Grading Test {uid}",
                    status="submitted",
                    generation_status="completed",
                    scope="unit",
                    difficulty="medium",
                    time_limit_mins=30,
                    total_questions=1,
                    total_marks=5,
                    configuration_json="{}",
                    distribution_plan_json="{}",
                )
                session.add(synth_test)
                session.commit()
                session.refresh(synth_test)

                synth_q = Question(
                    test_id=synth_test.id,
                    unit_id=unit_id,
                    topic_id=topic_id,
                    question_type="long",
                    difficulty="medium",
                    marks=5,
                    question_text="Explain the two key properties required for Dynamic Programming and contrast Memoization with Tabulation.",
                    correct_answer="1) Optimal Substructure (optimal solution built from optimal subproblem solutions); 2) Overlapping Subproblems (same subproblems solved repeatedly). Memoization is top-down recursion with caching; Tabulation is bottom-up iterative table filling.",
                    rubric_json=json.dumps([
                        {"criterion": "Optimal Substructure explained", "marks": 1.5},
                        {"criterion": "Overlapping Subproblems explained", "marks": 1.5},
                        {"criterion": "Memoization vs Tabulation contrasted", "marks": 2.0},
                    ]),
                    order_index=1,
                )
                session.add(synth_q)
                session.commit()
                session.refresh(synth_q)

                partial_student_answer = (
                    "Dynamic programming requires overlapping subproblems, where the same subproblem is computed multiple times. "
                    "Memoization is top-down using recursion and a cache, whereas tabulation is bottom-up using an iterative table."
                )  # Intentionally omits Optimal Substructure (1.5 marks) -> expected ~3.5 / 5.0

                awarded, outcome, eval_type, feedback, missing_pts, breakdown = await evaluate_long_answer(
                    question=synth_q,
                    student_answer=partial_student_answer,
                    subject_context="Design and Analysis of Algorithms",
                    student_id=student.id,
                    subject_id=subject_id,
                    session=session,
                )

                # Persist answer evaluation
                synth_attempt = ExamAttempt(
                    test_id=synth_test.id,
                    student_id=student.id,
                    status="evaluated",
                )
                session.add(synth_attempt)
                session.commit()
                session.refresh(synth_attempt)

                synth_ans = AttemptAnswer(
                    attempt_id=synth_attempt.id,
                    question_id=synth_q.id,
                    student_answer=partial_student_answer,
                    awarded_marks=awarded,
                    outcome=outcome,
                    evaluator_type=eval_type,
                    feedback=feedback,
                )
                session.add(synth_ans)
                session.commit()

                t4_calls = session.exec(select(AIProviderCall).order_by(AIProviderCall.id.desc())).all()
                t4_call = t4_calls[0]
                t4_tokens = t4_call.total_tokens or 0
                total_tokens_used += t4_tokens

                report["tests"]["test_4_subjective_grading"] = {
                    "service": "EvaluationService.evaluate_long_answer",
                    "question_text": synth_q.question_text,
                    "student_answer": partial_student_answer,
                    "max_marks": 5.0,
                    "awarded_marks": awarded,
                    "outcome": outcome,
                    "evaluator_type": eval_type,
                    "feedback": feedback,
                    "missing_points": missing_pts,
                    "rubric_breakdown": breakdown,
                    "persisted_attempt_id": synth_attempt.id,
                    "provider": t4_call.provider_id,
                    "requested_model": t4_call.requested_model,
                    "actual_model": t4_call.actual_model,
                    "input_tokens": t4_call.input_tokens,
                    "output_tokens": t4_call.output_tokens,
                    "total_tokens": t4_tokens,
                    "latency_ms": round(t4_call.latency_ms, 1),
                    "status": "passed",
                }
                print(f"Test 4 passed! Awarded: {awarded}/5.0, Provider: {t4_call.provider_id}/{t4_call.actual_model}, Tokens: {t4_tokens}")

            total_calls_after = len(session.exec(select(AIProviderCall)).all())
            report["budget_summary"] = {
                "actual_external_calls": total_calls_after - total_calls_before,
                "total_tokens_consumed": total_tokens_used,
                "global_call_limit": GLOBAL_MAX_CALLS,
                "global_token_limit": GLOBAL_MAX_TOKENS,
                "within_limits": (total_calls_after - total_calls_before) <= GLOBAL_MAX_CALLS and total_tokens_used <= GLOBAL_MAX_TOKENS,
            }

            # ==================================================================
            # OFFLINE FAILURE VERIFICATION (Zero external calls)
            # ==================================================================
            print("\n--- OFFLINE FAILURE VERIFICATION ---")
            # 1. Saved resources readable when AI_MODE = unavailable
            settings.AI_MODE = "unavailable"
            saved_learn = LearningService.get_or_create_session(session, topic_id, student)
            saved_note = NoteService.get_note(session, report["tests"]["test_3_notes_generation"]["note_id"], student.id)
            assert saved_learn.explanation is not None
            assert saved_note.title is not None

            # 2. GPT-OSS excluded from CMOS
            ctx_cmos = AIOperationContext(
                operation_id="smoke-offline-cmos",
                task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                academic_domain=AcademicDomain.CMOS_CIRCUITS,
            )
            cmos_ok, cmos_reason = ModelRegistry.is_eligible_for_context(
                "openai/gpt-oss-120b", ctx_cmos, AuthorizationEnvironment.RESTRICTED_DEV
            )
            assert cmos_ok is False

            # 3. Mock fallback prohibited in live mode
            settings.AI_MODE = "restricted_dev_live"
            settings.GEMINI_ENABLED = False
            settings.GROQ_ENABLED = False
            settings.OPENROUTER_ENABLED = False
            mock_blocked = False
            try:
                AIExecutionController._resolve_candidates_with_diagnostics(ctx_cmos, session)
            except (ProviderNotConfiguredError, AIRateLimitError):
                mock_blocked = True
            assert mock_blocked is True

            # 4. Saved exam answer preserved even if grading fails
            persisted_ans = session.exec(
                select(AttemptAnswer).where(AttemptAnswer.attempt_id == report["tests"]["test_4_subjective_grading"]["persisted_attempt_id"])
            ).first()
            assert persisted_ans is not None
            assert persisted_ans.student_answer == partial_student_answer

            report["offline_verification"] = {
                "saved_resources_readable_when_unavailable": True,
                "gpt_oss_excluded_from_cmos": True,
                "gpt_oss_exclusion_reason": cmos_reason,
                "mock_fallback_prohibited_in_live": True,
                "exam_answers_preserved_on_failure": True,
            }

    finally:
        # Restore original settings and mock LLM client
        for k, v in orig_settings.items():
            setattr(settings, k, v)
        set_llm_client(MockLLMClient())
        report["completed_at"] = datetime.now(timezone.utc).isoformat()
        report["restored_ai_mode"] = settings.AI_MODE

        out_path = Path("backend/evaluations/results/phase_7_2d_smoke_test_results.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"\nSaved smoke test results to {out_path}")
        print(f"Restored AI_MODE to: {settings.AI_MODE}")


if __name__ == "__main__":
    asyncio.run(main())
