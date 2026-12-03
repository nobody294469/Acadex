"""Phase 10B.2E Bounded Examination Generation, Validation & Grading Runner.

Supports:
  --mode mock  (default): Offline deterministic verification on an isolated temp SQLite DB.
               Zero external AI inference; preserves study.db untouched.
  --mode live: Controlled live evaluation on study.db (subject_id=156, student_id=111)
               strictly capped at max_calls=5, max_tokens=8000, max_retries=0.
               Requires explicit authorization env vars.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import sys
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlmodel import Session, SQLModel, create_engine, select

from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.schemas.test import (
    QuestionType,
    QuestionTypeConfig,
    TestConfigureRequest,
    TestDifficulty,
    TestScope,
    QuestionEmphasis,
)
from app.services.ai.types import AIOperationContext, EducationalTaskCategory
from app.services.test_service import TestService
from app.services.question_generator_service import QuestionGeneratorService
from app.services.exam_service import ExamService
from app.services.evaluation_service import evaluate_attempt
from app.services.mistake_service import MistakeService


# ---------------------------------------------------------------------------
# Deterministic Python Reference Verifiers (Task F)
# ---------------------------------------------------------------------------

def verify_master_theorem_case(
    a: int,
    b: int,
    d: float,
    log_power: int = 0,
) -> Dict[str, Any]:
    """Deterministically verifies T(n) = a T(n/b) + Theta(n^d * log^k n) via Master Theorem."""
    if a < 1 or b <= 1:
        raise ValueError(f"Master Theorem requires a >= 1 and b > 1; got a={a}, b={b}.")
    crit = math.log(a, b)
    eps = 1e-9
    if d < crit - eps:
        case = 1
        bound = f"Theta(n^{crit:.4g})" if abs(crit - round(crit)) > eps else f"Theta(n^{int(round(crit))})"
    elif abs(d - crit) <= eps and log_power >= 0:
        case = 2
        base_str = f"n^{int(round(crit))}" if abs(crit - round(crit)) <= eps else f"n^{crit:.4g}"
        k_plus_1 = log_power + 1
        bound = f"Theta({base_str} log^{k_plus_1} n)" if k_plus_1 > 1 else f"Theta({base_str} log n)"
    elif d > crit + eps:
        # Regularity check for f(n) = n^d: a * (n/b)^d = (a / b^d) * n^d <= c * n^d
        c_ratio = a / (b ** d)
        case = 3
        bound = f"Theta(n^{d:g})" if c_ratio < 1.0 else "Regularity check failed (Master Theorem N/A)"
        return {
            "a": a,
            "b": b,
            "d": d,
            "critical_exponent_log_b_a": round(crit, 6),
            "case": case,
            "regularity_c_ratio": round(c_ratio, 6),
            "regularity_holds": c_ratio < 1.0,
            "asymptotic_bound": bound,
        }
    else:
        case = 0
        bound = "Gap / non-standard log power (Master Theorem N/A)"

    return {
        "a": a,
        "b": b,
        "d": d,
        "critical_exponent_log_b_a": round(crit, 6),
        "case": case,
        "asymptotic_bound": bound,
    }


def verify_zero_one_knapsack(
    weights: List[int],
    values: List[int],
    capacity: int,
) -> Dict[str, Any]:
    """Exact O(n*W) dynamic programming solver for 0/1 Knapsack."""
    if len(weights) != len(values):
        raise ValueError("weights and values must have equal length.")
    n = len(weights)
    dp = [[0] * (capacity + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        w_i, v_i = weights[i - 1], values[i - 1]
        for w in range(capacity + 1):
            dp[i][w] = dp[i - 1][w]
            if w_i <= w:
                dp[i][w] = max(dp[i][w], dp[i - 1][w - w_i] + v_i)

    # Backtrack selected 1-based item indices
    selected_items: List[int] = []
    rem = capacity
    for i in range(n, 0, -1):
        if dp[i][rem] != dp[i - 1][rem]:
            selected_items.append(i)
            rem -= weights[i - 1]
    selected_items.reverse()

    return {
        "n": n,
        "capacity": capacity,
        "optimal_value": dp[n][capacity],
        "selected_items_1based": selected_items,
        "final_dp_row": dp[n],
    }


# ---------------------------------------------------------------------------
# Controlled Exam Configuration & Subjective Scenarios (Tasks D, G)
# ---------------------------------------------------------------------------

def build_phase_10b_2e_test_request(unit_ids: List[int], topic_ids: Optional[List[int]] = None) -> TestConfigureRequest:
    use_topics = bool(topic_ids)
    return TestConfigureRequest(
        title="Phase 10B.2E Controlled DAA Numerical Exam",
        scope=TestScope.SELECT_TOPICS if use_topics else TestScope.SELECT_UNITS,
        selected_unit_ids=[] if use_topics else unit_ids,
        selected_topic_ids=list(topic_ids or []),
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
        custom_instruction=(
            "Generate two university-style engineering numerical examination problems. The Master Theorem "
            "question must provide an actual recurrence and require case identification and intermediate "
            "calculations. The 0/1 Knapsack question must provide item weights, values and capacity and "
            "require the DP recurrence, table construction, optimal value and selected-item traceback. "
            "Both questions must be solvable and suitable for five marks."
        ),
    )


DEFAULT_SCENARIO_ANSWERS = {
    "master_theorem_partial": (
        "Given recurrence T(n) = 4T(n/2) + n. Here a = 4, b = 2, f(n) = n. "
        "Critical exponent log_b(a) = log_2(4) = 2, so n^(log_b a) = n^2. "
        "Since f(n) = n grows slower than n^2, this falls under Case 1 of Master Theorem, "
        "giving T(n) = Theta(n^2). (Omitted explicit epsilon > 0 polynomial gap proof.)"
    ),
    "knapsack_flawed_greedy": (
        "Using value-to-weight ratio greedy selection for 0/1 Knapsack instead of dynamic programming: "
        "picking highest ratio items first gives a suboptimal subset without building the DP table V[i, w]."
    ),
}


def _seed_isolated_mock_db() -> Tuple[Any, int, int, List[int]]:
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    with Session(engine) as s:
        student = Student(
            email="c2c_qa_live@example.com",
            full_name="QA Live Student",
            hashed_password="not-used-in-mock",
        )
        s.add(student)
        s.flush()

        subj = Subject(
            student_id=student.id,
            name="Design and Analysis of Algorithms",
            code="MM1001B",
        )
        s.add(subj)
        s.flush()

        u1 = Unit(subject_id=subj.id, title="Unit- I : Introduction", order=1)
        u4 = Unit(subject_id=subj.id, title="Unit IV: Dynamic Programming", order=4)
        s.add(u1)
        s.add(u4)
        s.flush()

        t1 = Topic(unit_id=u1.id, title="Masters' theorem", order=1)
        t4 = Topic(unit_id=u4.id, title="0/1 Knapsack Problem", order=1)
        s.add(t1)
        s.add(t4)
        s.commit()
        return engine, student.id, subj.id, [u1.id, u4.id]


async def run_evaluation(
    mode: str,
    skip_semantic_validator: bool = False,
    stage: str = "full",
) -> Dict[str, Any]:
    from app.core.config import settings
    from app.models.ai_usage import AIOperation, AIProviderCall
    from app.services.llm_client import reset_llm_client

    orig_settings = (
        settings.AI_MODE,
        settings.AI_AUTHORIZATION_TIER,
        settings.AI_FREE_ONLY,
        settings.GEMINI_ENABLED,
        settings.GROQ_ENABLED,
        settings.OPENROUTER_ENABLED,
        settings.AI_MAX_RETRIES,
    )

    if mode == "live":
        if os.environ.get("PHASE_10B_2E_AUTHORIZED") != "1":
            raise RuntimeError("Live mode requires PHASE_10B_2E_AUTHORIZED=1.")
        if os.environ.get("AI_MODE") != "restricted_dev_live":
            raise RuntimeError("Live mode requires AI_MODE=restricted_dev_live.")
        if os.environ.get("AI_AUTHORIZATION_TIER") != "restricted_dev":
            raise RuntimeError("Live mode requires AI_AUTHORIZATION_TIER=restricted_dev.")
        if os.environ.get("AI_FREE_ONLY", "").lower() != "true":
            raise RuntimeError("Live mode requires AI_FREE_ONLY=true.")
        if stage == "2e1" and skip_semantic_validator:
            raise RuntimeError("Stage 10B.2E-1 prohibits --skip-semantic-validator.")

        settings.AI_MODE = "restricted_dev_live"
        settings.AI_AUTHORIZATION_TIER = "restricted_dev"
        settings.AI_FREE_ONLY = True
        settings.GEMINI_ENABLED = (stage != "2e1d")
        settings.GROQ_ENABLED = (stage in ("2e1", "2e1d")) or (os.environ.get("GROQ_ENABLED", "").lower() == "true")
        settings.OPENROUTER_ENABLED = False
        settings.AI_MAX_RETRIES = 0
        reset_llm_client()

        db_url = f"sqlite:///{(BACKEND_DIR / 'study.db').as_posix()}"
        engine = create_engine(db_url, connect_args={"check_same_thread": False})
        with Session(engine) as s:
            student = s.exec(select(Student).where(Student.email == "c2c_qa_live@example.com")).first()
            if not student:
                raise RuntimeError("QA student c2c_qa_live@example.com not found in study.db")
            student_id = student.id
            subject_id = 156
            unit_ids = [372, 375]
            topic_ids = [815, 837]
    else:
        engine, student_id, subject_id, unit_ids = _seed_isolated_mock_db()
        topic_ids = None

    is_2e1 = stage == "2e1"
    is_2e1d = stage == "2e1d"
    op_ctx = AIOperationContext(
        operation_id=f"p10b2e-{stage}-{mode}-{uuid.uuid4().hex[:8]}",
        student_id=student_id,
        subject_id=subject_id,
        task=EducationalTaskCategory.QUESTION_VALIDATION if is_2e1d else EducationalTaskCategory.QUESTION_GENERATION,
        subject_name="Design and Analysis of Algorithms",
        call_budget=2 if is_2e1d else (4 if is_2e1 else 5),
        max_calls=2 if is_2e1d else (4 if is_2e1 else 5),
        max_tokens=6000 if is_2e1d else (13000 if is_2e1 else 8000),
        max_retries=0,
        output_token_budget=1024 if is_2e1d else (2500 if is_2e1 else 2000),
        preferred_provider="gemini" if (mode == "live" and not is_2e1d) else None,
        preferred_model="gemini-3.5-flash-lite" if (mode == "live" and not is_2e1d) else None,
    )

    try:
        with Session(engine) as session:
            student_obj = session.get(Student, student_id)
            assert student_obj is not None
            req = build_phase_10b_2e_test_request(unit_ids, topic_ids=topic_ids)
            test_read = TestService.create_test_configuration(
                session=session,
                subject_id=subject_id,
                student=student_obj,
                req=req,
            )

            candidate_hashes = {}
            if is_2e1d:
                import hashlib
                from app.schemas.question import QuestionBatchGenerationResponse
                src_path = REPO_ROOT / "docs" / "phase10b_2e_1b_live_samples" / "stage_2e1b_live_result.json"
                src_data = json.loads(src_path.read_text(encoding="utf-8"))
                recovered = []
                for op in src_data["ai_operations"]:
                    if op["task_category"] == "question_generation":
                        batch = QuestionBatchGenerationResponse.model_validate(op["final_outcome"])
                        for q in batch.questions:
                            candidate_hashes[f"slot_{q.slot_index}"] = hashlib.sha256(
                                q.model_dump_json().encode("utf-8")
                            ).hexdigest()
                            recovered.append((q, ("ai_live", "gemini", "gemini-3.5-flash-lite")))
                gen_resp = await QuestionGeneratorService.revalidate_and_persist_candidates(
                    session=session,
                    test_id=test_read.id,
                    student_id=student_id,
                    candidates=recovered,
                    operation_context=op_ctx,
                    perform_semantic_ai_check=not skip_semantic_validator,
                )
            else:
                gen_resp = await QuestionGeneratorService.generate_test_questions(
                    session=session,
                    test_id=test_read.id,
                    student_id=student_id,
                    perform_semantic_ai_check=not skip_semantic_validator,
                    operation_context=op_ctx,
                    allow_repairs=not is_2e1,
                )

            questions = session.exec(
                select(Question).where(Question.test_id == test_read.id).order_by(Question.slot_index)
            ).all()

            ai_ops = session.exec(
                select(AIOperation).where(AIOperation.operation_id.like(f"{op_ctx.operation_id}-%")).order_by(AIOperation.id)
            ).all()
            ai_calls = []
            for op in ai_ops:
                calls = session.exec(
                    select(AIProviderCall).where(AIProviderCall.operation_id == op.operation_id).order_by(AIProviderCall.id)
                ).all()
                for c in calls:
                    ai_calls.append(
                        {
                            "operation_id": op.operation_id,
                            "task_category": op.task_category,
                            "op_status": op.status,
                            "final_outcome": op.final_outcome,
                            "provider_id": c.provider_id,
                            "requested_model": c.requested_model,
                            "actual_model": c.actual_model,
                            "call_status": c.status,
                            "input_tokens": c.input_tokens,
                            "output_tokens": c.output_tokens,
                            "total_tokens": c.total_tokens,
                            "latency_ms": c.latency_ms,
                            "error_category": c.error_category,
                            "retry_reason": c.retry_reason,
                        }
                    )

            if is_2e1 or is_2e1d:
                return {
                    "mode": mode,
                    "stage": stage,
                    "operation_id": op_ctx.operation_id,
                    "calls_made": op_ctx.calls_made,
                    "max_calls": op_ctx.max_calls,
                    "tokens_consumed": op_ctx.tokens_consumed,
                    "max_tokens": op_ctx.max_tokens,
                    "test_id": test_read.id,
                    "test_title": test_read.title,
                    "total_marks": test_read.total_marks,
                    "time_limit_mins": test_read.time_limit_mins,
                    "generation_status": gen_resp.generation_status,
                    "batches_executed": gen_resp.batches_count,
                    "repairs_executed": gen_resp.repair_attempts_count,
                    "candidate_hashes": candidate_hashes,
                    "questions": [
                        {
                            "id": q.id,
                            "slot_index": q.slot_index,
                            "unit_id": q.unit_id,
                            "primary_topic_id": q.primary_topic_id,
                            "question_type": q.question_type,
                            "difficulty": q.difficulty,
                            "marks": q.marks,
                            "question_text": q.question_text,
                            "correct_answer": q.correct_answer,
                            "explanation": q.explanation,
                            "solution_steps": json.loads(q.solution_steps_json) if q.solution_steps_json else None,
                            "rubric": json.loads(q.rubric_json) if q.rubric_json else None,
                            "numerical_data": json.loads(q.numerical_data_json) if q.numerical_data_json else None,
                            "validation_status": q.validation_status,
                            "provenance": q.provenance,
                            "provider": q.provider,
                            "model": q.model,
                        }
                        for q in questions
                    ],
                    "ai_calls": ai_calls,
                }

            attempt_detail = ExamService.start_or_get_active_attempt(
                session=session,
                test_id=test_read.id,
                student_id=student_id,
            )
            assert len(questions) == 2, f"Expected 2 generated questions, got {len(questions)}"

            ExamService.save_answer(
                session=session,
                attempt_id=attempt_detail.id,
                question_id=questions[0].id,
                answer_text=DEFAULT_SCENARIO_ANSWERS["master_theorem_partial"],
                student_id=student_id,
            )
            ExamService.save_answer(
                session=session,
                attempt_id=attempt_detail.id,
                question_id=questions[1].id,
                answer_text=DEFAULT_SCENARIO_ANSWERS["knapsack_flawed_greedy"],
                student_id=student_id,
            )

            submit_resp = ExamService.submit_attempt(
                session=session,
                attempt_id=attempt_detail.id,
                student_id=student_id,
            )

            eval_result = await evaluate_attempt(
                session=session,
                attempt_id=attempt_detail.id,
                student_id=student_id,
                operation_context=op_ctx,
            )

            mistakes = MistakeService.sync_mistakes_for_attempt(
                session=session,
                attempt_id=attempt_detail.id,
                student_id=student_id,
            )

            q_evals = session.exec(
                select(QuestionEvaluation).where(QuestionEvaluation.attempt_id == attempt_detail.id)
            ).all()

            return {
                "mode": mode,
                "stage": stage,
                "operation_id": op_ctx.operation_id,
                "calls_made": op_ctx.calls_made,
                "max_calls": op_ctx.max_calls,
                "tokens_consumed": op_ctx.tokens_consumed,
                "max_tokens": op_ctx.max_tokens,
                "test_id": test_read.id,
                "generation_status": gen_resp.generation_status,
                "batches_executed": gen_resp.batches_count,
                "repairs_executed": gen_resp.repair_attempts_count,
                "attempt_id": attempt_detail.id,
                "submission_status": submit_resp.status,
                "evaluation_status": eval_result.evaluation_status,
                "obtained_marks": eval_result.obtained_marks,
                "total_marks": test_read.total_marks,
                "percentage": eval_result.percentage,
                "mistakes_synced": mistakes.model_dump(),
                "question_evaluations": [
                    {
                        "question_id": qe.question_id,
                        "awarded_marks": qe.awarded_marks,
                        "max_marks": qe.max_marks,
                        "outcome": qe.outcome,
                        "evaluator_type": qe.evaluator_type,
                    }
                    for qe in q_evals
                ],
                "ai_calls": ai_calls,
                "reference_verifier_sanity": {
                    "master_theorem_4_2_1": verify_master_theorem_case(4, 2, 1.0),
                    "knapsack_4_items": verify_zero_one_knapsack([2, 3, 4, 5], [3, 4, 5, 6], 5),
                },
            }
    finally:
        (
            settings.AI_MODE,
            settings.AI_AUTHORIZATION_TIER,
            settings.AI_FREE_ONLY,
            settings.GEMINI_ENABLED,
            settings.GROQ_ENABLED,
            settings.OPENROUTER_ENABLED,
            settings.AI_MAX_RETRIES,
        ) = orig_settings
        reset_llm_client()


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 10B.2E Bounded Exam Evaluation Runner")
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--stage", choices=["full", "2e1", "2e1d"], default="full")
    parser.add_argument(
        "--skip-semantic-validator",
        action="store_true",
        help="Skip secondary AI semantic check (only when single-model independence is blocked).",
    )
    args = parser.parse_args()

    result = asyncio.run(
        run_evaluation(
            mode=args.mode,
            skip_semantic_validator=args.skip_semantic_validator,
            stage=args.stage,
        )
    )
    if args.stage == "2e1d" and args.mode == "live":
        out_dir = REPO_ROOT / "docs" / "phase10b_2e_1d_live_samples"
        out_file = out_dir / "stage_2e1d_live_result.json"
    elif args.stage == "2e1" and args.mode == "live":
        out_dir = REPO_ROOT / "docs" / "phase10b_2e_1b_live_samples"
        out_file = out_dir / "stage_2e1b_live_result.json"
    else:
        out_dir = REPO_ROOT / "docs" / "phase10b_2e_prep_samples"
        out_file = out_dir / f"{args.mode}_{args.stage}_eval_summary.json"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
