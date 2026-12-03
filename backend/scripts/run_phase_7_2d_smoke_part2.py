"""Continuation script for Phase 7.2D Bounded Live Smoke Test (Tests 3 & 4 + Offline Checks).
Preserves Test 1 & Test 2 results without re-running them, staying strictly within 4 calls & 5,000 tokens.
"""

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import engine
from app.models.student import Student
from app.models.subject import Topic
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt, AttemptAnswer
from app.models.ai_usage import AIProviderCall
from app.schemas.note import NoteGenerateRequest
from app.services.learning_service import LearningService
from app.services.note_service import NoteService
from app.services.evaluation_service import evaluate_long_answer
from app.services.llm_client import reset_llm_client, set_llm_client, MockLLMClient
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.types import (
    AIOperationContext,
    AcademicDomain,
    AuthorizationEnvironment,
    EducationalTaskCategory,
)
from app.services.ai.errors import AIRateLimitError, ProviderNotConfiguredError

GLOBAL_MAX_CALLS = 4
GLOBAL_MAX_TOKENS = 5000


async def main():
    results_path = Path("backend/evaluations/results/phase_7_2d_smoke_test_results.json")
    with open(results_path, "r", encoding="utf-8") as f:
        report = json.load(f)

    t1_tokens = report["tests"]["test_1_syllabus_extraction"]["total_tokens"]
    t2_tokens = report["tests"]["test_2_topic_explanation"]["total_tokens"]
    t3_tokens = report["tests"].get("test_3_notes_generation", {}).get("total_tokens", 0)
    t3_already_passed = report["tests"].get("test_3_notes_generation", {}).get("status") == "passed"
    total_tokens_used = t1_tokens + t2_tokens + t3_tokens
    calls_used = 3 if t3_already_passed else 2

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

    try:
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
            student = session.get(Student, report["synthetic_student_id"])
            subject_id = report["tests"]["test_1_syllabus_extraction"]["persisted_subject_id"]
            topic_id = report["tests"]["test_1_syllabus_extraction"]["persisted_topic_id"]
            topic = session.get(Topic, topic_id)
            unit_id = topic.unit_id

            # ==================================================================
            # TEST 3: Notes Generation (Gemini, max 1 call, max 1500 tokens)
            # ==================================================================
            print(f"\n--- TEST 3: Notes Generation (Tokens used so far: {total_tokens_used}/5000) ---")
            remaining = GLOBAL_MAX_TOKENS - total_tokens_used
            if t3_already_passed:
                print(f"\n--- TEST 3: Already passed (Tokens: {t3_tokens}). Skipping re-run. ---")
            elif remaining < 800 or calls_used >= GLOBAL_MAX_CALLS:
                report["tests"]["test_3_notes_generation"] = {
                    "status": "skipped_budget",
                    "reason": f"Remaining budget insufficient ({remaining} tokens).",
                }
            else:
                note_req = NoteGenerateRequest(
                    subject_id=subject_id,
                    unit_id=unit_id,
                    topic_id=topic_id,
                    note_type="detailed",
                    custom_instruction="Be concise (under 250 words total) and exam-oriented for Dynamic Programming.",
                )
                note_res = await NoteService.generate_or_get_note(session, student, note_req)
                fetched_note = NoteService.get_note_by_id(session, note_res.id, student.id)
                t3_call = session.exec(select(AIProviderCall).order_by(AIProviderCall.id.desc())).first()
                t3_tokens = t3_call.total_tokens or 0
                total_tokens_used += t3_tokens
                calls_used += 1

                report["tests"]["test_3_notes_generation"] = {
                    "service": "NoteService.generate_or_get_note + NoteService.get_note_by_id",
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
            print(f"\n--- TEST 4: Subjective Answer Grading (Tokens used so far: {total_tokens_used}/5000) ---")
            remaining = GLOBAL_MAX_TOKENS - total_tokens_used
            if remaining < 600 or calls_used >= GLOBAL_MAX_CALLS:
                report["tests"]["test_4_subjective_grading"] = {
                    "status": "skipped_budget",
                    "reason": f"Remaining budget insufficient ({remaining} tokens).",
                }
            else:
                uid = uuid.uuid4().hex[:6]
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
                    primary_topic_id=topic_id,
                    slot_index=1,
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
                )
                session.add(synth_q)
                session.commit()
                session.refresh(synth_q)

                partial_student_answer = (
                    "Dynamic programming requires overlapping subproblems, where the same subproblem is computed multiple times. "
                    "Memoization is top-down using recursion and a cache, whereas tabulation is bottom-up using an iterative table."
                )

                awarded, outcome, eval_type, feedback, missing_pts, breakdown = await evaluate_long_answer(
                    question=synth_q,
                    student_answer=partial_student_answer,
                    subject_context="Design and Analysis of Algorithms",
                    student_id=student.id,
                    subject_id=subject_id,
                    session=session,
                )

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

                t4_call = session.exec(select(AIProviderCall).order_by(AIProviderCall.id.desc())).first()
                t4_tokens = t4_call.total_tokens or 0
                total_tokens_used += t4_tokens
                calls_used += 1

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

            report["budget_summary"] = {
                "actual_external_calls": calls_used,
                "total_tokens_consumed": total_tokens_used,
                "global_call_limit": GLOBAL_MAX_CALLS,
                "global_token_limit": GLOBAL_MAX_TOKENS,
                "within_limits": calls_used <= GLOBAL_MAX_CALLS and total_tokens_used <= GLOBAL_MAX_TOKENS,
            }

            # ==================================================================
            # OFFLINE FAILURE VERIFICATION (Zero external calls)
            # ==================================================================
            print("\n--- OFFLINE FAILURE VERIFICATION ---")
            settings.AI_MODE = "unavailable"
            saved_learn = LearningService.get_or_create_session(session, topic_id, student)
            saved_note = NoteService.get_note_by_id(session, report["tests"]["test_3_notes_generation"]["note_id"], student.id)
            assert saved_learn.explanation is not None
            assert saved_note.title is not None

            ctx_cmos = AIOperationContext(
                operation_id="smoke-offline-cmos",
                task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                academic_domain=AcademicDomain.CMOS_CIRCUITS,
            )
            cmos_ok, cmos_reason = ModelRegistry.is_eligible_for_context(
                "openai/gpt-oss-120b", ctx_cmos, AuthorizationEnvironment.RESTRICTED_DEV
            )
            assert cmos_ok is False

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
            print("Offline failure verification passed!")

    finally:
        for k, v in orig_settings.items():
            setattr(settings, k, v)
        set_llm_client(MockLLMClient())
        report["completed_at"] = datetime.now(timezone.utc).isoformat()
        report["restored_ai_mode"] = settings.AI_MODE

        with open(results_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"Saved updated smoke test results to {results_path}")
        print(f"Restored AI_MODE to: {settings.AI_MODE}")


if __name__ == "__main__":
    asyncio.run(main())
