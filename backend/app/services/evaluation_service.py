"""Evaluation Service for Phase 5D.

Core principles:
- Deterministic exact evaluation for MCQ (Zero Gemini calls).
- Deterministic numerical evaluation with tolerance and unit normalization (Zero Gemini calls).
- Rubric-based semantic evaluation for Short and Long answers via LLMClient.
- Zero Gemini calls for unanswered questions (awarded 0 marks immediately).
- Strict bounds validation: 0 <= awarded_marks <= max_marks.
- Rubric consistency: sum(rubric criteria marks) == awarded_marks.
- Evaluation lifecycle separate from exam lifecycle.
- Idempotent and concurrency-safe evaluation.
"""

import json
import logging
import math
import re
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple, Any

from fastapi import HTTPException, status
from sqlmodel import Session, select

from app.core.config import settings

from app.models.attempt import ExamAttempt, AttemptAnswer
from app.models.test import Test
from app.models.question import Question
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.schemas.evaluation import (
    ShortAnswerEvaluationOutput,
    LongAnswerEvaluationOutput,
    RubricCriterionResult,
    EvaluationResultRead,
    QuestionEvaluationItem,
)
from app.prompts.evaluate_answers import (
    SHORT_ANSWER_SYSTEM_PROMPT,
    LONG_ANSWER_SYSTEM_PROMPT,
    build_short_answer_eval_prompt,
    build_long_answer_eval_prompt,
)
from app.services.llm_client import get_llm_client
from app.services.ai.types import EducationalTaskCategory

logger = logging.getLogger("studiy.evaluation")


class EvaluationError(Exception):
    """Raised when an evaluation invariant is violated or evaluation fails."""
    pass


# ---------------------------------------------------------------------------
# Unit Normalization & Numerical Evaluation
# ---------------------------------------------------------------------------

UNIT_NORMALIZATION = {
    "mhz": "mhz", "megahertz": "mhz",
    "khz": "khz", "kilohertz": "khz",
    "ghz": "ghz", "gigahertz": "ghz",
    "hz": "hz", "hertz": "hz",
    "v": "v", "volt": "v", "volts": "v",
    "mv": "mv", "millivolt": "mv", "millivolts": "mv",
    "a": "a", "amp": "a", "amps": "a", "ampere": "a", "amperes": "a",
    "ma": "ma", "milliamp": "ma", "milliamps": "ma", "milliampere": "ma",
    "s": "s", "sec": "s", "secs": "s", "second": "s", "seconds": "s",
    "ms": "ms", "msec": "ms", "millisecond": "ms", "milliseconds": "ms",
    "us": "us", "usec": "us", "microsecond": "us", "microseconds": "us", "μs": "us",
    "ns": "ns", "nsec": "ns", "nanosecond": "ns", "nanoseconds": "ns",
    "bps": "bps", "bits/s": "bps", "bit/s": "bps",
    "kbps": "kbps", "kbits/s": "kbps",
    "mbps": "mbps", "mbits/s": "mbps",
    "b": "b", "byte": "b", "bytes": "b",
    "kb": "kb", "kbyte": "kb", "kbytes": "kb", "kilobyte": "kb", "kilobytes": "kb",
    "mb": "mb", "mbyte": "mb", "mbytes": "mb", "megabyte": "mb", "megabytes": "mb",
    "gb": "gb", "gbyte": "gb", "gbytes": "gb", "gigabyte": "gb", "gigabytes": "gb",
    "ohm": "ohm", "ohms": "ohm", "ω": "ohm",
    "kohm": "kohm", "kohms": "kohm", "kω": "kohm",
    "%": "%", "percent": "%", "percentage": "%",
}

NUMERIC_RE = re.compile(r"^([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)\s*(.*)$")


def normalize_unit(unit_str: Optional[str]) -> str:
    if not unit_str:
        return ""
    cleaned = unit_str.strip().lower().rstrip(".,")
    return UNIT_NORMALIZATION.get(cleaned, cleaned)


def parse_numeric_with_unit(text: Optional[str]) -> Tuple[Optional[float], str]:
    if not text:
        return None, ""
    cleaned = text.strip()
    match = NUMERIC_RE.match(cleaned)
    if not match:
        return None, ""
    val_str, unit_part = match.groups()
    try:
        val = float(val_str)
        normalized_unit = normalize_unit(unit_part)
        return val, normalized_unit
    except ValueError:
        return None, ""


def is_numeric_close(actual: float, expected: float, abs_tol: float = 0.05, rel_tol: float = 0.02) -> bool:
    diff = abs(actual - expected)
    if diff <= abs_tol:
        return True
    if expected != 0.0 and (diff / abs(expected)) <= rel_tol:
        return True
    return False


# ---------------------------------------------------------------------------
# Evaluators for Individual Question Types
# ---------------------------------------------------------------------------

def evaluate_mcq(
    question: Question,
    student_answer: Optional[str]
) -> Tuple[float, str, str, Optional[str]]:
    """Deterministic MCQ evaluator (Zero LLM calls).

    Returns: (awarded_marks, outcome, evaluator_type, feedback)
    """
    max_marks = float(question.marks)
    if not student_answer or not student_answer.strip():
        return 0.0, "unanswered", "unanswered", "Question was not answered."

    # Normalize whitespace for comparison
    student_clean = student_answer.strip()
    correct_clean = (question.correct_answer or "").strip()

    if student_clean.lower() == correct_clean.lower():
        feedback = question.explanation or "Correct answer selected."
        return max_marks, "correct", "deterministic_mcq", feedback
    else:
        feedback = question.explanation or f"Incorrect. Correct answer is: {question.correct_answer}"
        return 0.0, "incorrect", "deterministic_mcq", feedback


def evaluate_numerical(
    question: Question,
    student_answer: Optional[str],
    abs_tol: float = 0.05,
    rel_tol: float = 0.02
) -> Tuple[float, str, str, Optional[str]]:
    """Deterministic Numerical evaluator (Zero LLM calls).

    Returns: (awarded_marks, outcome, evaluator_type, feedback)
    """
    max_marks = float(question.marks)
    if not student_answer or not student_answer.strip():
        return 0.0, "unanswered", "unanswered", "Question was not answered."

    student_val, student_unit = parse_numeric_with_unit(student_answer)
    if student_val is None:
        return 0.0, "incorrect", "deterministic_numerical", "Could not parse submitted numerical value."

    # Parse expected answer and units
    expected_source = question.correct_answer or ""
    expected_val, expected_unit_from_ans = parse_numeric_with_unit(expected_source)
    expected_unit = None
    if question.numerical_data_json:
        try:
            nd = json.loads(question.numerical_data_json)
            expected_unit = nd.get("units")
        except Exception:
            pass
    if not expected_unit:
        expected_unit = expected_unit_from_ans
    expected_unit = normalize_unit(expected_unit)

    if expected_val is None:
        # Fallback if question model answer couldn't be parsed
        return 0.0, "incorrect", "deterministic_numerical", "Internal error: Question model answer could not be parsed."

    # Check units if expected
    if expected_unit:
        if student_unit and student_unit != expected_unit:
            return (
                0.0,
                "incorrect",
                "deterministic_numerical",
                f"Unit mismatch: expected '{expected_unit}', but received '{student_unit}'."
            )

    # Check numeric value tolerance
    if is_numeric_close(student_val, expected_val, abs_tol=abs_tol, rel_tol=rel_tol):
        return max_marks, "correct", "deterministic_numerical", f"Correct numerical answer ({student_val})."
    else:
        return (
            0.0,
            "incorrect",
            "deterministic_numerical",
            f"Incorrect value. Received {student_val}, expected {expected_val} (±{abs_tol} abs, ±{int(rel_tol*100)}% rel)."
        )


def _validate_feedback_consistency(awarded: float, max_marks: int, feedback: str) -> None:
    """Rejects contradictory evaluator feedback that claims full/outstanding mastery
    when partial or zero marks were awarded.
    """
    low = (feedback or "").lower()
    if awarded < max_marks * 0.85:
        contradictory_phrases = (
            "outstanding answer",
            "satisfying all rubric criteria",
            "full credit awarded",
            "perfect answer",
        )
        if any(p in low for p in contradictory_phrases):
            raise EvaluationError(
                f"Evaluator feedback contradicts awarded score ({awarded}/{max_marks})."
            )


async def evaluate_short_answer(
    question: Question,
    student_answer: Optional[str],
    subject_context: Optional[str] = None,
    student_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    session: Optional[Any] = None,
    operation_context: Optional[Any] = None,
) -> Tuple[float, str, str, Optional[str], List[str]]:
    """Semantic Short Answer evaluator via LLMClient.

    Returns: (awarded_marks, outcome, evaluator_type, feedback, missing_points)
    """
    max_marks = float(question.marks)
    if not student_answer or not student_answer.strip():
        return 0.0, "unanswered", "unanswered", "Question was not answered.", ["Answer omitted."]

    key_points: List[str] = []
    if question.rubric_json:
        try:
            raw = json.loads(question.rubric_json)
            if isinstance(raw, list):
                key_points = [item if isinstance(item, str) else str(item) for item in raw]
        except Exception:
            key_points = []

    llm = get_llm_client()
    user_prompt = build_short_answer_eval_prompt(
        question_text=question.question_text,
        max_marks=question.marks,
        reference_answer=question.correct_answer,
        key_points=key_points,
        student_answer=student_answer.strip(),
        subject_context=subject_context
    )

    # Bounded retry loop for safety (respecting operation_context.max_retries if supplied)
    from app.services.ai.types import AIOperationContext
    max_attempts = 1 if (operation_context is not None and getattr(operation_context, "max_retries", 1) == 0) else 2
    last_err = None
    for attempt in range(max_attempts):
        if operation_context is not None:
            can_ok, can_msg = operation_context.can_call()
            if not can_ok:
                raise EvaluationError(f"Evaluation operation budget exhausted: {can_msg}")
            child_ctx = AIOperationContext(
                operation_id=f"{operation_context.operation_id}-sa-q{question.id}-a{attempt}-{uuid.uuid4().hex[:4]}",
                student_id=operation_context.student_id,
                subject_id=operation_context.subject_id,
                task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                academic_domain=operation_context.academic_domain,
                subject_name=subject_context or operation_context.subject_name,
                call_budget=operation_context.call_budget,
                calls_made=operation_context.calls_made,
                max_calls=operation_context.max_calls,
                max_tokens=operation_context.max_tokens,
                tokens_consumed=operation_context.tokens_consumed,
                max_retries=operation_context.max_retries,
                output_token_budget=min(operation_context.output_token_budget, 1500),
                remaining_token_budget=operation_context.remaining_token_budget,
                preferred_provider=operation_context.preferred_provider,
                preferred_model=operation_context.preferred_model,
                exclude_models=list(operation_context.exclude_models),
                deadline=operation_context.deadline,
            )
        else:
            child_ctx = None

        try:
            call_kwargs: Dict[str, Any] = {
                "task": EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                "student_id": student_id,
                "subject_id": subject_id,
                "subject_name": subject_context,
                "session": session,
            }
            if child_ctx is not None:
                call_kwargs["context"] = child_ctx
            eval_output, meta = await llm.generate_structured_with_meta(
                system_prompt=SHORT_ANSWER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=ShortAnswerEvaluationOutput,
                **call_kwargs,
            )
            awarded = eval_output.awarded_marks

            # Strict bounds validation
            if awarded < 0.0 or awarded > max_marks:
                raise EvaluationError(
                    f"AI evaluator returned out-of-bounds score: {awarded} for max marks {max_marks}"
                )
            _validate_feedback_consistency(awarded, max_marks, eval_output.feedback)

            outcome = "correct" if awarded >= max_marks * 0.85 else ("partial" if awarded > 0 else "incorrect")
            return (
                round(awarded, 2),
                outcome,
                "ai_semantic_short",
                eval_output.feedback,
                eval_output.missing_points
            )
        except Exception as e:
            last_err = e
            logger.warning(f"Short answer evaluation retry {attempt+1} failed: {e}")
        finally:
            if operation_context is not None and child_ctx is not None:
                operation_context.calls_made = max(operation_context.calls_made, child_ctx.calls_made)
                operation_context.tokens_consumed = max(operation_context.tokens_consumed, child_ctx.tokens_consumed)
                if operation_context.max_tokens is not None:
                    operation_context.remaining_token_budget = max(
                        0, operation_context.max_tokens - operation_context.tokens_consumed
                    )

    raise EvaluationError(f"Short answer evaluation failed after retry: {last_err}")


_RUBRIC_MARKS_RE = re.compile(
    r"(?:\(|\[|—|-|:)\s*(\d+(?:\.\d+)?)\s*(?:marks?|pts?|points?)\s*(?:\)|\])?",
    re.IGNORECASE,
)


def parse_and_validate_rubric_criteria(raw_rubric: Any, question_max_marks: float) -> List[dict]:
    """Parses rubric criteria and enforces deterministic mark-sum integrity."""
    if not isinstance(raw_rubric, list) or len(raw_rubric) == 0:
        return []

    parsed: List[dict] = []
    explicit_flags: List[bool] = []
    for item in raw_rubric:
        if isinstance(item, dict):
            criterion_text = str(item.get("criterion", "Criterion")).strip()
            if "marks" in item and item["marks"] is not None:
                c_marks = round(float(item["marks"]), 2)
                if c_marks <= 0:
                    raise EvaluationError(f"Malformed rubric criterion '{criterion_text}': marks must be > 0.")
                parsed.append({"criterion": criterion_text, "marks": c_marks})
                explicit_flags.append(True)
            else:
                parsed.append({"criterion": criterion_text, "marks": None})
                explicit_flags.append(False)
        elif isinstance(item, str):
            criterion_text = item.strip()
            matches = _RUBRIC_MARKS_RE.findall(criterion_text)
            if matches:
                c_marks = round(float(matches[-1]), 2)
                if c_marks <= 0:
                    raise EvaluationError(f"Malformed rubric criterion '{criterion_text}': marks must be > 0.")
                parsed.append({"criterion": criterion_text, "marks": c_marks})
                explicit_flags.append(True)
            else:
                parsed.append({"criterion": criterion_text, "marks": None})
                explicit_flags.append(False)

    if not parsed:
        return []

    if all(explicit_flags):
        total_alloc = round(sum(float(c["marks"]) for c in parsed), 2)
        if abs(total_alloc - float(question_max_marks)) > 0.05:
            raise EvaluationError(
                f"Malformed rubric: criterion maxima sum to {total_alloc}, expected {float(question_max_marks)}."
            )
        return parsed

    if any(explicit_flags):
        raise EvaluationError(
            "Malformed rubric: some criteria specify mark allocations while others do not."
        )

    # Plain-text criteria without explicit weights: distribute question_max_marks evenly (exact sum)
    n = len(parsed)
    base = round(float(question_max_marks) / n, 2)
    running = 0.0
    for idx, c in enumerate(parsed):
        if idx < n - 1:
            c["marks"] = base
            running = round(running + base, 2)
        else:
            c["marks"] = round(float(question_max_marks) - running, 2)
    return parsed


async def evaluate_long_answer(
    question: Question,
    student_answer: Optional[str],
    subject_context: Optional[str] = None,
    student_id: Optional[int] = None,
    subject_id: Optional[int] = None,
    session: Optional[Any] = None,
    operation_context: Optional[Any] = None,
) -> Tuple[float, str, str, Optional[str], List[str], List[dict]]:
    """Semantic Long Answer evaluator with rubric breakdown via LLMClient.

    Returns: (awarded_marks, outcome, evaluator_type, feedback, missing_points, rubric_breakdown)
    """
    max_marks = float(question.marks)
    if not student_answer or not student_answer.strip():
        return 0.0, "unanswered", "unanswered", "Question was not answered.", ["Answer omitted."], []

    rubric_criteria: List[dict] = []
    if question.rubric_json:
        raw = json.loads(question.rubric_json)
        rubric_criteria = parse_and_validate_rubric_criteria(raw, max_marks)

    llm = get_llm_client()
    user_prompt = build_long_answer_eval_prompt(
        question_text=question.question_text,
        max_marks=question.marks,
        reference_answer=question.correct_answer,
        rubric_criteria=rubric_criteria,
        student_answer=student_answer.strip(),
        subject_context=subject_context
    )

    from app.services.ai.types import AIOperationContext
    max_attempts = 1 if (operation_context is not None and getattr(operation_context, "max_retries", 1) == 0) else 2
    last_err = None
    for attempt in range(max_attempts):
        if operation_context is not None:
            can_ok, can_msg = operation_context.can_call()
            if not can_ok:
                raise EvaluationError(f"Evaluation operation budget exhausted: {can_msg}")
            child_ctx = AIOperationContext(
                operation_id=f"{operation_context.operation_id}-la-q{question.id}-a{attempt}-{uuid.uuid4().hex[:4]}",
                student_id=operation_context.student_id,
                subject_id=operation_context.subject_id,
                task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                academic_domain=operation_context.academic_domain,
                subject_name=subject_context or operation_context.subject_name,
                call_budget=operation_context.call_budget,
                calls_made=operation_context.calls_made,
                max_calls=operation_context.max_calls,
                max_tokens=operation_context.max_tokens,
                tokens_consumed=operation_context.tokens_consumed,
                max_retries=operation_context.max_retries,
                output_token_budget=min(operation_context.output_token_budget, 2000),
                remaining_token_budget=operation_context.remaining_token_budget,
                preferred_provider=operation_context.preferred_provider,
                preferred_model=operation_context.preferred_model,
                exclude_models=list(operation_context.exclude_models),
                deadline=operation_context.deadline,
            )
        else:
            child_ctx = None

        try:
            call_kwargs_la: Dict[str, Any] = {
                "task": EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
                "student_id": student_id,
                "subject_id": subject_id,
                "subject_name": subject_context,
                "session": session,
            }
            if child_ctx is not None:
                call_kwargs_la["context"] = child_ctx
            eval_output, meta = await llm.generate_structured_with_meta(
                system_prompt=LONG_ANSWER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=LongAnswerEvaluationOutput,
                **call_kwargs_la,
            )
            awarded = eval_output.awarded_marks

            # Strict bounds validation
            if awarded < 0.0 or awarded > max_marks:
                raise EvaluationError(
                    f"AI evaluator returned out-of-bounds score: {awarded} for max marks {max_marks}"
                )
            _validate_feedback_consistency(awarded, max_marks, eval_output.feedback)

            # Rubric consistency validation: sum(rubric) must equal awarded_marks
            if eval_output.rubric_results:
                for idx, r in enumerate(eval_output.rubric_results):
                    if r.marks_awarded < 0.0:
                        raise EvaluationError(
                            f"AI evaluator returned negative criterion score: {r.marks_awarded}"
                        )
                    if rubric_criteria and idx < len(rubric_criteria) and isinstance(rubric_criteria[idx], dict):
                        c_max = float(rubric_criteria[idx].get("marks", max_marks))
                        if r.marks_awarded > c_max + 0.05:
                            raise EvaluationError(
                                f"AI evaluator criterion score ({r.marks_awarded}) exceeds criterion max ({c_max})"
                            )
                rubric_sum = sum(r.marks_awarded for r in eval_output.rubric_results)
                if abs(rubric_sum - awarded) > 0.05:
                    raise EvaluationError(
                        f"AI evaluator rubric sum ({rubric_sum}) does not equal awarded_marks ({awarded})"
                    )
            _validate_feedback_consistency(awarded, max_marks, eval_output.feedback)

            outcome = "correct" if awarded >= max_marks * 0.85 else ("partial" if awarded > 0 else "incorrect")
            rubric_dicts = [r.model_dump() for r in eval_output.rubric_results]
            return (
                round(awarded, 2),
                outcome,
                "ai_semantic_long",
                eval_output.feedback,
                eval_output.missing_points,
                rubric_dicts
            )
        except Exception as e:
            last_err = e
            logger.warning(f"Long answer evaluation retry {attempt+1} failed: {e}")
        finally:
            if operation_context is not None and child_ctx is not None:
                operation_context.calls_made = max(operation_context.calls_made, child_ctx.calls_made)
                operation_context.tokens_consumed = max(operation_context.tokens_consumed, child_ctx.tokens_consumed)
                if operation_context.max_tokens is not None:
                    operation_context.remaining_token_budget = max(
                        0, operation_context.max_tokens - operation_context.tokens_consumed
                    )

    raise EvaluationError(f"Long answer evaluation failed after retry: {last_err}")


# ---------------------------------------------------------------------------
# Attempt Evaluation Orchestrator
# ---------------------------------------------------------------------------

async def evaluate_attempt(
    session: Session,
    attempt_id: int,
    student_id: int,
    operation_context: Optional[Any] = None,
) -> EvaluationResult:
    """Orchestrates complete evaluation of an exam attempt.

    Enforces:
    - Attempt must belong to student.
    - Attempt must be submitted or auto_submitted.
    - Test maximum marks invariant: sum(questions.marks) == test.total_marks.
    - Evaluation state machine: not_evaluated -> evaluating -> completed / failed.
    - Idempotent: returns existing result if already completed.
    - Zero AI calls for MCQ, numerical, and unanswered.
    """
    attempt = session.get(ExamAttempt, attempt_id)
    if not attempt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam attempt not found.")
    if attempt.student_id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this exam attempt.")

    # Status check: only submitted or auto_submitted can be evaluated
    if attempt.status not in ("submitted", "auto_submitted"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot evaluate attempt with status '{attempt.status}'. Attempt must be submitted."
        )

    # Concurrency and Idempotency checks
    if attempt.evaluation_status == "completed":
        existing_result = session.exec(
            select(EvaluationResult).where(EvaluationResult.attempt_id == attempt.id)
        ).first()
        if existing_result:
            return existing_result

    if attempt.evaluation_status == "evaluating":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Evaluation is already in progress for this attempt."
        )

    # Mark state as evaluating
    attempt.evaluation_status = "evaluating"
    session.add(attempt)
    session.commit()

    test = session.get(Test, attempt.test_id)
    if not test:
        attempt.evaluation_status = "failed"
        session.add(attempt)
        session.commit()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Associated test not found.")

    # Verify maximum marks invariant: sum(question.marks) == test.total_marks
    questions = session.exec(
        select(Question).where(Question.test_id == test.id).order_by(Question.slot_index)
    ).all()

    if not questions:
        attempt.evaluation_status = "failed"
        session.add(attempt)
        session.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No questions found for this test.")

    total_q_marks = sum(q.marks for q in questions)
    if total_q_marks != test.total_marks:
        attempt.evaluation_status = "failed"
        session.add(attempt)
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Test marks invariant violated: sum(question.marks)={total_q_marks} != test.total_marks={test.total_marks}"
        )

    # Load submitted answers
    answers = session.exec(
        select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
    ).all()
    answer_map: Dict[int, str] = {a.question_id: (a.answer_text or "") for a in answers}

    # Find or create EvaluationResult row
    eval_result = session.exec(
        select(EvaluationResult).where(EvaluationResult.attempt_id == attempt.id)
    ).first()

    if not eval_result:
        eval_result = EvaluationResult(
            attempt_id=attempt.id,
            test_id=test.id,
            student_id=student_id,
            evaluation_status="evaluating",
            total_marks=test.total_marks,
            obtained_marks=0.0,
            percentage=0.0,
            total_questions=len(questions),
            answered_questions=len([a for a in answer_map.values() if a.strip()]),
        )
        session.add(eval_result)
        session.commit()
        session.refresh(eval_result)
    else:
        eval_result.evaluation_status = "evaluating"
        eval_result.error_message = None
        eval_result.answered_questions = len([a for a in answer_map.values() if a.strip()])
        # Remove any previous partial question evaluations for clean retry
        old_qes = session.exec(
            select(QuestionEvaluation).where(QuestionEvaluation.evaluation_result_id == eval_result.id)
        ).all()
        for qe in old_qes:
            session.delete(qe)
        session.commit()

    total_obtained = 0.0
    evaluated_items: List[QuestionEvaluation] = []

    if operation_context is None:
        from app.models.ai_usage import AIOperation
        from app.services.ai.types import AIOperationContext
        subj_q_count = sum(
            1 for q in questions
            if q.question_type in ("short_answer", "long_answer") and answer_map.get(q.id, "").strip()
        )
        max_eval_calls = max(1, subj_q_count * 2) if subj_q_count > 0 else 1
        operation_context = AIOperationContext(
            operation_id=f"eval-attempt-{attempt.id}",
            student_id=student_id,
            subject_id=test.subject_id,
            task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
            subject_name=test.subject.name if test.subject else test.title,
            call_budget=max_eval_calls,
            max_calls=max_eval_calls,
            output_token_budget=2000,
        )
        prior_ops = session.exec(
            select(AIOperation).where(AIOperation.operation_id.like(f"eval-attempt-{attempt.id}-%"))
        ).all()
        if prior_ops:
            operation_context.calls_made = len(prior_ops)
            operation_context.tokens_consumed = sum((op.total_tokens or 0) for op in prior_ops)

    try:
        for q in questions:
            student_ans = answer_map.get(q.id, "")
            awarded = 0.0
            outcome = "incorrect"
            eval_type = "unanswered"
            feedback = None
            missing_pts: List[str] = []
            rubric_bd: List[dict] = []

            if not student_ans.strip():
                # Unanswered: 0 marks, zero LLM calls
                awarded = 0.0
                outcome = "unanswered"
                eval_type = "unanswered"
                feedback = "Question was not answered."
            elif q.question_type == "mcq":
                awarded, outcome, eval_type, feedback = evaluate_mcq(q, student_ans)
            elif q.question_type == "numerical":
                awarded, outcome, eval_type, feedback = evaluate_numerical(q, student_ans)
            elif q.question_type == "short_answer":
                subject_ctx = test.subject.name if test.subject else test.title
                awarded, outcome, eval_type, feedback, missing_pts = await evaluate_short_answer(
                    q, student_ans, subject_context=subject_ctx,
                    student_id=student_id, subject_id=test.subject_id, session=session,
                    operation_context=operation_context,
                )
            elif q.question_type == "long_answer":
                subject_ctx = test.subject.name if test.subject else test.title
                awarded, outcome, eval_type, feedback, missing_pts, rubric_bd = await evaluate_long_answer(
                    q, student_ans, subject_context=subject_ctx,
                    student_id=student_id, subject_id=test.subject_id, session=session,
                    operation_context=operation_context,
                )
            else:
                raise EvaluationError(f"Unsupported question type '{q.question_type}' for evaluation.")

            qe = QuestionEvaluation(
                evaluation_result_id=eval_result.id,
                attempt_id=attempt.id,
                question_id=q.id,
                awarded_marks=awarded,
                max_marks=q.marks,
                outcome=outcome,
                evaluator_type=eval_type,
                student_answer=student_ans if student_ans.strip() else None,
                feedback=feedback,
                missing_points_json=json.dumps(missing_pts) if missing_pts else None,
                rubric_breakdown_json=json.dumps(rubric_bd) if rubric_bd else None,
            )
            session.add(qe)
            evaluated_items.append(qe)
            total_obtained += awarded

        # Verify all questions evaluated
        if len(evaluated_items) != len(questions):
            raise EvaluationError(
                f"Evaluation completeness check failed: {len(evaluated_items)}/{len(questions)} questions evaluated."
            )

        # Calculate final percentage
        percentage = round((total_obtained / float(test.total_marks)) * 100.0, 2)
        total_obtained = round(total_obtained, 2)

        eval_result.obtained_marks = total_obtained
        eval_result.percentage = percentage
        eval_result.evaluation_status = "completed"
        eval_result.evaluated_at = datetime.now(timezone.utc)
        eval_result.error_message = None
        eval_result.provenance = "mock" if settings.AI_MODE.lower() == "mock" else "ai_live"
        if eval_result.provenance == "mock":
            eval_result.provider = "mock"
            eval_result.model = "mock-academic-engine"

        attempt.evaluation_status = "completed"

        session.add(eval_result)
        session.add(attempt)
        session.commit()
        session.refresh(eval_result)

        # Protect genuine mastery/weakness analytics from Demo Mode evaluations
        if eval_result.provenance != "mock":
            from app.services.progress_service import ProgressService
            q_by_id = {q.id: q for q in questions}
            t_stats: dict = {}
            for qe in evaluated_items:
                q_obj = q_by_id.get(qe.question_id)
                if not q_obj:
                    continue
                tid = q_obj.primary_topic_id
                st = t_stats.setdefault(tid, {"max": 0.0, "obt": 0.0, "evaluated_count": 0})
                st["max"] += float(qe.max_marks)
                st["obt"] += float(qe.awarded_marks)
                st["evaluated_count"] += 1
            for tid, st in t_stats.items():
                st["score_percentage"] = round((st["obt"] / st["max"]) * 100.0, 1) if st["max"] > 0 else 0.0
            ProgressService.on_test_evaluated(
                session=session,
                student_id=student_id,
                subject_id=test.subject_id,
                test_id=test.id,
                attempt_id=attempt.id,
                test_title=test.title,
                percentage=percentage,
                topic_stats=t_stats,
            )

        return eval_result

    except HTTPException:
        raise
    except Exception as e:
        session.rollback()
        logger.error(f"Attempt {attempt_id} evaluation failed: {e}", exc_info=True)
        eval_result.evaluation_status = "failed"
        eval_result.error_message = str(e)
        attempt.evaluation_status = "failed"
        session.add(eval_result)
        session.add(attempt)
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Evaluation failed: {str(e)}"
        )


def get_attempt_results(
    session: Session,
    attempt_id: int,
    student_id: int
) -> EvaluationResultRead:
    """Retrieves full evaluation results and question breakdown for a student's attempt.

    Enforces student isolation and ensures attempt has completed evaluation.
    """
    attempt = session.get(ExamAttempt, attempt_id)
    if not attempt:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam attempt not found.")
    if attempt.student_id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this exam attempt.")

    test = session.get(Test, attempt.test_id)
    if not test:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Associated test not found.")

    eval_result = session.exec(
        select(EvaluationResult).where(EvaluationResult.attempt_id == attempt.id)
    ).first()

    if not eval_result:
        # Return pending/not_evaluated status
        return EvaluationResultRead(
            attempt_id=attempt.id,
            test_id=test.id,
            test_title=test.title,
            submission_status=attempt.status,
            evaluation_status=attempt.evaluation_status,
            submitted_at=attempt.submitted_at,
            total_marks=test.total_marks,
            obtained_marks=0.0,
            percentage=0.0,
            total_questions=test.total_questions,
            answered_questions=0,
            question_evaluations=[],
            error_message="Evaluation has not been performed yet."
        )

    # Load questions and evaluations
    qes = session.exec(
        select(QuestionEvaluation).where(QuestionEvaluation.evaluation_result_id == eval_result.id)
    ).all()
    qe_map = {item.question_id: item for item in qes}

    questions = session.exec(
        select(Question).where(Question.test_id == test.id).order_by(Question.slot_index)
    ).all()

    items: List[QuestionEvaluationItem] = []
    for q in questions:
        qe = qe_map.get(q.id)
        missing_points: List[str] = []
        rubric_breakdown: List[RubricCriterionResult] = []

        if qe:
            if qe.missing_points_json:
                try:
                    missing_points = json.loads(qe.missing_points_json)
                except Exception:
                    pass
            if qe.rubric_breakdown_json:
                try:
                    raw_rb = json.loads(qe.rubric_breakdown_json)
                    rubric_breakdown = [RubricCriterionResult(**r) for r in raw_rb]
                except Exception:
                    pass

        # Parse options if MCQ
        options_list = None
        if q.options_json:
            try:
                options_list = json.loads(q.options_json)
            except Exception:
                options_list = None

        # Parse solution steps if numerical
        solution_steps_list = None
        if q.solution_steps_json:
            try:
                solution_steps_list = json.loads(q.solution_steps_json)
            except Exception:
                solution_steps_list = None

        unit_str = None
        if q.numerical_data_json:
            try:
                nd = json.loads(q.numerical_data_json)
                unit_str = nd.get("units")
            except Exception:
                unit_str = None

        item = QuestionEvaluationItem(
            id=qe.id if qe else None,
            attempt_id=attempt.id,
            question_id=q.id,
            awarded_marks=qe.awarded_marks if qe else 0.0,
            max_marks=q.marks,
            outcome=qe.outcome if qe else "unanswered",
            evaluator_type=qe.evaluator_type if qe else "unanswered",
            student_answer=qe.student_answer if qe else None,
            feedback=qe.feedback if qe else None,
            missing_points=missing_points,
            rubric_breakdown=rubric_breakdown,
            question_text=q.question_text,
            question_type=q.question_type,
            options=options_list,
            correct_answer=q.correct_answer,
            reference_answer=q.correct_answer if q.question_type in ("short_answer", "long_answer") else None,
            solution_steps=solution_steps_list,
            explanation=q.explanation,
            unit=unit_str
        )
        items.append(item)

    # Determine if non-correct questions are fully synchronized to the mistake bank
    unresolved_q_ids = [
        qe.question_id for qe in qes
        if qe.outcome in ("incorrect", "partial", "unanswered")
    ]
    if not unresolved_q_ids:
        mistakes_synced = True
    else:
        from app.models.mistake import Mistake
        synced_ids = session.exec(
            select(Mistake.question_id).where(
                Mistake.attempt_id == attempt.id,
                Mistake.question_id.in_(unresolved_q_ids)
            )
        ).all()
        mistakes_synced = len(set(synced_ids)) == len(set(unresolved_q_ids))

    return EvaluationResultRead(
        id=eval_result.id,
        attempt_id=attempt.id,
        test_id=test.id,
        test_title=test.title,
        submission_status=attempt.status,
        evaluation_status=eval_result.evaluation_status,
        submitted_at=attempt.submitted_at,
        evaluated_at=eval_result.evaluated_at,
        total_marks=eval_result.total_marks,
        obtained_marks=eval_result.obtained_marks,
        percentage=eval_result.percentage,
        total_questions=eval_result.total_questions,
        answered_questions=eval_result.answered_questions,
        question_evaluations=items,
        error_message=eval_result.error_message,
        mistakes_synced=mistakes_synced,
        provenance=getattr(eval_result, "provenance", None),
        provider=getattr(eval_result, "provider", None),
        model=getattr(eval_result, "model", None),
    )
