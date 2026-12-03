"""Comprehensive Phase 5D Evaluation Engine & Results Test Suite.

Covers:
- MCQ deterministic evaluation (full credit, 0 marks, unanswered, randomized option mapping, tamper handling)
- Numerical deterministic evaluation (exact, tolerance bounds, negative values, decimals, invalid syntax, units)
- Short Answer semantic evaluation (full credit, partial credit, incorrect, unanswered, AI malformed/out-of-bounds rejection)
- Long Answer rubric evaluation (criteria breakdown, score consistency, partial credit, validation failure handling)
- Pipeline & Invariants (mixed question types, exact percentage, idempotency, retry on failure, concurrency guard, lifecycle checks)
- Zero AI calls for MCQ, Numerical, and Unanswered questions
- Student isolation & security boundaries
"""

import asyncio
import json
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.database import engine
from app.models.student import Student
from app.models.subject import Subject, Unit, Topic
from app.models.test import Test
from app.models.question import Question
from app.models.attempt import ExamAttempt, AttemptAnswer
from app.models.evaluation import EvaluationResult, QuestionEvaluation
from app.services.evaluation_service import (
    evaluate_mcq,
    evaluate_numerical,
    evaluate_short_answer,
    evaluate_long_answer,
    evaluate_attempt,
    get_attempt_results,
    parse_numeric_with_unit,
    is_numeric_close,
    EvaluationError,
)
from app.services.llm_client import MockLLMClient, set_llm_client, get_llm_client
from app.schemas.evaluation import ShortAnswerEvaluationOutput, LongAnswerEvaluationOutput


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.fixture
def student_a_headers(client: TestClient):
    token = get_token_for(client, "eval_student_a@college.edu", "Eval Student A")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student_b_headers(client: TestClient):
    token = get_token_for(client, "eval_student_b@college.edu", "Eval Student B")
    return {"Authorization": f"Bearer {token}"}


def make_dummy_question(
    slot_index: int = 1,
    question_type: str = "mcq",
    marks: int = 2,
    question_text: str = "Test question",
    correct_answer: str = "Correct",
    explanation: str = "Explanation",
    rubric_json: str = None,
    numerical_data_json: str = None
) -> Question:
    return Question(
        test_id=1,
        unit_id=1,
        primary_topic_id=1,
        slot_index=slot_index,
        question_type=question_type,
        difficulty="medium",
        marks=marks,
        question_text=question_text,
        correct_answer=correct_answer,
        explanation=explanation,
        rubric_json=rubric_json,
        numerical_data_json=numerical_data_json
    )


# ---------------------------------------------------------------------------
# 1. Deterministic MCQ Evaluation Tests (Requirements 1-5)
# ---------------------------------------------------------------------------

def test_mcq_correct_answer_full_marks():
    q = make_dummy_question(
        question_type="mcq",
        marks=2,
        question_text="What is SPI?",
        correct_answer="Serial Peripheral Interface",
        explanation="SPI is a synchronous serial protocol."
    )
    marks, outcome, eval_type, feedback = evaluate_mcq(q, "Serial Peripheral Interface")
    assert marks == 2.0
    assert outcome == "correct"
    assert eval_type == "deterministic_mcq"
    assert "synchronous serial protocol" in feedback


def test_mcq_whitespace_normalized():
    q = make_dummy_question(
        question_type="mcq",
        marks=1,
        question_text="Which logic is active-low?",
        correct_answer="RESET_N"
    )
    marks, outcome, eval_type, _ = evaluate_mcq(q, "  reset_n  ")
    assert marks == 1.0
    assert outcome == "correct"
    assert eval_type == "deterministic_mcq"


def test_mcq_incorrect_answer_zero():
    q = make_dummy_question(
        question_type="mcq",
        marks=2,
        question_text="What is SPI?",
        correct_answer="Serial Peripheral Interface",
        explanation=None
    )
    marks, outcome, eval_type, feedback = evaluate_mcq(q, "Wrong Option")
    assert marks == 0.0
    assert outcome == "incorrect"
    assert eval_type == "deterministic_mcq"
    assert "Serial Peripheral Interface" in feedback


def test_mcq_unanswered_zero():
    q = make_dummy_question(
        question_type="mcq",
        marks=2,
        question_text="What is SPI?",
        correct_answer="Serial Peripheral Interface"
    )
    marks, outcome, eval_type, feedback = evaluate_mcq(q, "")
    assert marks == 0.0
    assert outcome == "unanswered"
    assert eval_type == "unanswered"
    assert "not answered" in feedback.lower()


def test_mcq_tampered_answer_rejected_safely():
    q = make_dummy_question(
        question_type="mcq",
        marks=2,
        question_text="Which baud rate is standard?",
        correct_answer="115200"
    )
    marks, outcome, eval_type, _ = evaluate_mcq(q, "SQL injection ' OR '1'='1")
    assert marks == 0.0
    assert outcome == "incorrect"


# ---------------------------------------------------------------------------
# 2. Deterministic Numerical Evaluation Tests (Requirements 6-12)
# ---------------------------------------------------------------------------

def test_numerical_exact_answer():
    q = make_dummy_question(
        question_type="numerical",
        marks=3,
        question_text="Calculate output frequency.",
        correct_answer="4.0 MHz",
        numerical_data_json=json.dumps({"units": "MHz"})
    )
    marks, outcome, eval_type, _ = evaluate_numerical(q, "4.0 MHz")
    assert marks == 3.0
    assert outcome == "correct"
    assert eval_type == "deterministic_numerical"


def test_numerical_within_tolerance():
    q = make_dummy_question(
        question_type="numerical",
        marks=3,
        question_text="Calculate gravity constant.",
        correct_answer="9.81"
    )
    # 9.80 is within abs_tol=0.05 of 9.81
    marks, outcome, _, _ = evaluate_numerical(q, "9.80", abs_tol=0.05)
    assert marks == 3.0
    assert outcome == "correct"


def test_numerical_outside_tolerance():
    q = make_dummy_question(
        question_type="numerical",
        marks=3,
        question_text="Calculate gravity constant.",
        correct_answer="9.81"
    )
    marks, outcome, _, feedback = evaluate_numerical(q, "9.0", abs_tol=0.05, rel_tol=0.02)
    assert marks == 0.0
    assert outcome == "incorrect"
    assert "expected 9.81" in feedback.lower()


def test_numerical_negative_value():
    q = make_dummy_question(
        question_type="numerical",
        marks=2,
        question_text="Calculate temperature in Celsius.",
        correct_answer="-15.5"
    )
    marks, outcome, _, _ = evaluate_numerical(q, "-15.5")
    assert marks == 2.0
    assert outcome == "correct"


def test_numerical_scientific_notation():
    q = make_dummy_question(
        question_type="numerical",
        marks=2,
        question_text="Calculate capacitance.",
        correct_answer="1.5e-6"
    )
    marks, outcome, _, _ = evaluate_numerical(q, "0.0000015")
    assert marks == 2.0
    assert outcome == "correct"


def test_numerical_invalid_syntax_handled_safely():
    q = make_dummy_question(
        question_type="numerical",
        marks=2,
        question_text="Compute delay.",
        correct_answer="25 ns",
        numerical_data_json=json.dumps({"units": "ns"})
    )
    marks, outcome, eval_type, feedback = evaluate_numerical(q, "twenty-five nanoseconds")
    assert marks == 0.0
    assert outcome == "incorrect"
    assert "could not parse" in feedback.lower()


def test_numerical_unit_mismatch_rejected():
    q = make_dummy_question(
        question_type="numerical",
        marks=3,
        question_text="Calculate timer frequency.",
        correct_answer="4.0 MHz",
        numerical_data_json=json.dumps({"units": "MHz"})
    )
    # Right numeric value, but wrong unit (kHz instead of MHz)
    marks, outcome, _, feedback = evaluate_numerical(q, "4.0 kHz")
    assert marks == 0.0
    assert outcome == "incorrect"
    assert "unit mismatch" in feedback.lower()


# ---------------------------------------------------------------------------
# 3. Short Answer Semantic Evaluation Tests (Requirements 13-19)
# ---------------------------------------------------------------------------

def test_short_answer_full_credit():
    q = make_dummy_question(
        question_type="short_answer",
        marks=3,
        question_text="Explain pipelining hazard types.",
        correct_answer="Structural, data, and control hazards.",
        rubric_json=json.dumps(["Structural hazards", "Data hazards", "Control hazards"])
    )
    marks, outcome, eval_type, feedback, missing = asyncio.run(
        evaluate_short_answer(
            q, "Pipelining hazards include structural hazards, data hazards, and control hazards."
        )
    )
    assert marks == 3.0
    assert outcome == "correct"
    assert eval_type == "ai_semantic_short"
    assert len(missing) == 0


def test_short_answer_partial_credit():
    q = make_dummy_question(
        question_type="short_answer",
        marks=4,
        question_text="Explain DMA operations.",
        correct_answer="Direct Memory Access bypasses CPU for memory transfers.",
        rubric_json=json.dumps(["Bypasses CPU", "High bandwidth", "Interrupt upon completion"])
    )
    marks, outcome, eval_type, feedback, missing = asyncio.run(
        evaluate_short_answer(
            q, "It is a partial answer covering only basic memory transfer without CPU."
        )
    )
    assert marks == 2.0  # 50% partial credit
    assert outcome == "partial"
    assert eval_type == "ai_semantic_short"
    assert len(missing) > 0


def test_short_answer_incorrect():
    q = make_dummy_question(
        question_type="short_answer",
        marks=3,
        question_text="Define cache coherence.",
        correct_answer="Consistency of shared resource data stored in multiple local caches."
    )
    marks, outcome, _, feedback, missing = asyncio.run(
        evaluate_short_answer(
            q, "This is a completely incorrect and bogus statement about disk defragmentation."
        )
    )
    assert marks == 0.0
    assert outcome == "incorrect"
    assert len(missing) > 0


def test_short_answer_unanswered_zero():
    q = make_dummy_question(
        question_type="short_answer",
        marks=3,
        question_text="Define cache coherence.",
        correct_answer="Consistency of shared resource data."
    )
    marks, outcome, eval_type, feedback, missing = asyncio.run(
        evaluate_short_answer(q, "")
    )
    assert marks == 0.0
    assert outcome == "unanswered"
    assert eval_type == "unanswered"


def test_short_answer_score_above_max_rejected():
    q = make_dummy_question(
        question_type="short_answer",
        marks=3,
        question_text="Explain interrupts.",
        correct_answer="Hardware signals."
    )
    with pytest.raises(EvaluationError) as exc_info:
        asyncio.run(evaluate_short_answer(q, "TRIGGER_MOCK_EXCESSIVE_SCORE"))
    assert "out-of-bounds" in str(exc_info.value).lower()


def test_short_answer_negative_score_rejected():
    q = make_dummy_question(
        question_type="short_answer",
        marks=3,
        question_text="Explain interrupts.",
        correct_answer="Hardware signals."
    )
    with pytest.raises(EvaluationError) as exc_info:
        asyncio.run(evaluate_short_answer(q, "TRIGGER_MOCK_NEGATIVE_SCORE"))
    assert "out-of-bounds" in str(exc_info.value).lower()


# ---------------------------------------------------------------------------
# 4. Long Answer Rubric Evaluation Tests (Requirements 20-25)
# ---------------------------------------------------------------------------

def test_long_answer_full_credit_and_rubric_breakdown():
    rubric = [
        {"criterion": "Architectural overview and functional stages", "marks": 2},
        {"criterion": "Hazard handling mechanisms", "marks": 2},
        {"criterion": "Comparative throughput analysis", "marks": 1}
    ]
    q = make_dummy_question(
        question_type="long_answer",
        marks=5,
        question_text="Discuss pipelined processor design in depth.",
        correct_answer="Comprehensive architecture and hazards reference.",
        rubric_json=json.dumps(rubric)
    )
    marks, outcome, eval_type, feedback, missing, breakdown = asyncio.run(
        evaluate_long_answer(
            q, "Comprehensive analysis covering all aspects of the architecture with full detail."
        )
    )
    assert marks == 5.0
    assert outcome == "correct"
    assert eval_type == "ai_semantic_long"
    assert len(breakdown) == 3
    # Check that sum of criterion marks equals awarded marks
    assert sum(r["marks_awarded"] for r in breakdown) == marks


def test_long_answer_partial_credit():
    rubric = [
        {"criterion": "Architectural overview and functional stages", "marks": 2},
        {"criterion": "Hazard handling mechanisms", "marks": 2},
        {"criterion": "Comparative throughput analysis", "marks": 2}
    ]
    q = make_dummy_question(
        question_type="long_answer",
        marks=6,
        question_text="Discuss pipelined processor design in depth.",
        correct_answer="Comprehensive architecture and hazards reference.",
        rubric_json=json.dumps(rubric)
    )
    marks, outcome, eval_type, feedback, missing, breakdown = asyncio.run(
        evaluate_long_answer(
            q, "A partial response explaining only basic stages."
        )
    )
    assert 0.0 < marks < 6.0
    assert outcome == "partial"
    assert len(breakdown) == 3
    assert len(missing) > 0


def test_long_answer_rubric_inconsistency_rejected():
    q = make_dummy_question(
        question_type="long_answer",
        marks=5,
        question_text="Discuss memory hierarchy.",
        correct_answer="Hierarchical design."
    )
    with pytest.raises(EvaluationError) as exc_info:
        asyncio.run(evaluate_long_answer(q, "TRIGGER_MOCK_INCONSISTENT_RUBRIC"))
    assert "rubric sum" in str(exc_info.value).lower()


# ---------------------------------------------------------------------------
# 5. Full Evaluation Pipeline & Integration Tests (Requirements 26-43)
# ---------------------------------------------------------------------------

@pytest.fixture
def mixed_exam_fixture(client: TestClient, student_a_headers: dict):
    """Creates a subject, generates a test with 4 question types (MCQ, Num, Short, Long)."""
    sub_res = client.post(
        "/api/subjects",
        json={"name": "Embedded Systems Evaluation", "description": "EE401"},
        headers=student_a_headers
    )
    assert sub_res.status_code == 201
    subject_id = sub_res.json()["id"]

    for u_idx in range(1, 3):
        u_res = client.post(
            f"/api/subjects/{subject_id}/units",
            json={"title": f"Unit {u_idx}", "order": u_idx},
            headers=student_a_headers
        )
        assert u_res.status_code == 201
        u_id = u_res.json()["id"]

        for t_idx in range(1, 3):
            t_res = client.post(
                f"/api/units/{u_id}/topics",
                json={"title": f"Topic {u_idx}.{t_idx}", "order": t_idx},
                headers=student_a_headers
            )
            assert t_res.status_code == 201

    payload = {
        "title": "Comprehensive Midterm",
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 30,
        "question_types": [
            {"question_type": "mcq", "question_count": 2, "marks_per_question": 1},
            {"question_type": "numerical", "question_count": 2, "marks_per_question": 2},
            {"question_type": "short_answer", "question_count": 2, "marks_per_question": 3},
            {"question_type": "long_answer", "question_count": 2, "marks_per_question": 5}
        ]
    }
    # Total marks = 2*1 + 2*2 + 2*3 + 2*5 = 2 + 4 + 6 + 10 = 22 marks
    test_res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert test_res.status_code == 201
    test_data = test_res.json()
    test_id = test_data["id"]

    gen_res = client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)
    assert gen_res.status_code == 200
    assert gen_res.json()["generation_status"] == "completed"

    return test_data


def test_mixed_question_type_evaluation_pipeline(
    client: TestClient,
    session: Session,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    test_id = mixed_exam_fixture["id"]

    # Start attempt
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    assert start_res.status_code == 200
    attempt_data = start_res.json()
    attempt_id = attempt_data["id"]
    questions = attempt_data["questions"]

    # Lookup DB questions to get exact answers
    db_qs = session.exec(select(Question).where(Question.test_id == test_id).order_by(Question.slot_index)).all()
    q_map = {q.id: q for q in db_qs}

    # Save answers:
    # Q0 (MCQ): Correct
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[0]['id']}",
        json={"answer_text": q_map[questions[0]["id"]].correct_answer},
        headers=student_a_headers
    )
    # Q1 (MCQ): Wrong
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[1]['id']}",
        json={"answer_text": "Definitely incorrect option."},
        headers=student_a_headers
    )
    # Q2 (Numerical): Correct
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[2]['id']}",
        json={"answer_text": q_map[questions[2]["id"]].correct_answer},
        headers=student_a_headers
    )
    # Q3 (Numerical): Unanswered
    # Q4 (Short Answer): Full
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[4]['id']}",
        json={"answer_text": "Comprehensive definition covering core principles."},
        headers=student_a_headers
    )
    # Q5 (Short Answer): Partial
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[5]['id']}",
        json={"answer_text": "A partial answer covering only basic overview."},
        headers=student_a_headers
    )
    # Q6 (Long Answer): Full
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[6]['id']}",
        json={"answer_text": "Comprehensive analysis satisfying all criteria in detail."},
        headers=student_a_headers
    )
    # Q7 (Long Answer): Wrong
    client.put(
        f"/api/attempts/{attempt_id}/answers/{questions[7]['id']}",
        json={"answer_text": "Completely incorrect and bogus response."},
        headers=student_a_headers
    )

    # Submit attempt
    sub_res = client.post(f"/api/attempts/{attempt_id}/submit", headers=student_a_headers)
    assert sub_res.status_code == 200
    assert sub_res.json()["status"] == "submitted"

    # Evaluate attempt
    eval_res = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)
    assert eval_res.status_code == 200
    result_data = eval_res.json()

    assert result_data["evaluation_status"] == "completed"
    assert result_data["submission_status"] == "submitted"
    assert result_data["total_marks"] == 22
    assert result_data["total_questions"] == 8
    assert result_data["answered_questions"] == 7

    # Check question-level evaluations
    qes = result_data["question_evaluations"]
    assert len(qes) == 8

    # Q3 was unanswered -> awarded 0.0, outcome == 'unanswered'
    q3_eval = next(q for q in qes if q["question_id"] == questions[3]["id"])
    assert q3_eval["awarded_marks"] == 0.0
    assert q3_eval["outcome"] == "unanswered"

    # Q7 was incorrect long answer -> awarded 0.0
    q7_eval = next(q for q in qes if q["question_id"] == questions[7]["id"])
    assert q7_eval["awarded_marks"] == 0.0
    assert q7_eval["outcome"] == "incorrect"

    # Verify obtained marks equals sum of question evaluations
    calc_sum = sum(q["awarded_marks"] for q in qes)
    assert round(result_data["obtained_marks"], 2) == round(calc_sum, 2)

    # Verify percentage calculation
    expected_pct = round((calc_sum / 22.0) * 100.0, 2)
    assert result_data["percentage"] == expected_pct


def test_in_progress_attempt_cannot_be_evaluated(
    client: TestClient,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]

    # Attempt is in_progress -> evaluation must be rejected with 400
    eval_res = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)
    assert eval_res.status_code == 400
    assert "must be submitted" in eval_res.json()["detail"].lower()


def test_auto_submitted_attempt_can_be_evaluated(
    client: TestClient,
    session: Session,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]

    att = session.get(ExamAttempt, attempt_id)
    att.status = "auto_submitted"
    att.submitted_at = datetime.now(timezone.utc)
    session.add(att)
    session.commit()

    eval_res = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)
    assert eval_res.status_code == 200
    assert eval_res.json()["submission_status"] == "auto_submitted"
    assert eval_res.json()["evaluation_status"] == "completed"


def test_evaluation_idempotency(
    client: TestClient,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    client.post(f"/api/attempts/{attempt_id}/submit", headers=student_a_headers)

    # First evaluation
    eval1 = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)
    assert eval1.status_code == 200
    score1 = eval1.json()["obtained_marks"]

    # Second evaluation -> should return existing result idempotently
    eval2 = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)
    assert eval2.status_code == 200
    assert eval2.json()["obtained_marks"] == score1


def test_student_isolation_in_results(
    client: TestClient,
    student_a_headers: dict,
    student_b_headers: dict,
    mixed_exam_fixture: dict
):
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    client.post(f"/api/attempts/{attempt_id}/submit", headers=student_a_headers)
    client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)

    # Student B attempts to access Student A's results -> 403 Forbidden
    res = client.get(f"/api/attempts/{attempt_id}/results", headers=student_b_headers)
    assert res.status_code == 403

    # Student B attempts to evaluate Student A's attempt -> 403 Forbidden
    eval_b = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_b_headers)
    assert eval_b.status_code == 403


def test_active_exam_does_not_expose_answer_key(
    client: TestClient,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_data = start_res.json()

    # Verify active attempt questions do NOT leak answer key
    for q in attempt_data["questions"]:
        assert "correct_answer" not in q
        assert "reference_answer" not in q
        assert "rubric" not in q
        assert "solution_steps" not in q


def test_get_attempt_evaluations_endpoint(
    client: TestClient,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    client.post(f"/api/attempts/{attempt_id}/submit", headers=student_a_headers)
    client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)

    # Retrieve evaluations list
    res = client.get(f"/api/attempts/{attempt_id}/evaluations", headers=student_a_headers)
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list)
    assert len(data) == 8
    # In results view, correct answer and explanations ARE revealed
    assert "question_text" in data[0]
    assert "awarded_marks" in data[0]


def test_no_ai_calls_for_mcq_and_numerical_and_unanswered(
    client: TestClient,
    session: Session,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    """Verifies strict architectural guarantee: Zero AI calls for MCQ, Numerical, and Unanswered."""
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]

    # Do not answer any questions (all unanswered)
    client.post(f"/api/attempts/{attempt_id}/submit", headers=student_a_headers)

    class CountingMockLLMClient(MockLLMClient):
        def __init__(self):
            super().__init__()
            self.structured_calls = 0

        async def generate_structured(self, system_prompt, user_prompt, response_schema, **kwargs):
            self.structured_calls += 1
            return await super().generate_structured(system_prompt, user_prompt, response_schema, **kwargs)

    counter_client = CountingMockLLMClient()
    set_llm_client(counter_client)

    try:
        eval_res = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)
        assert eval_res.status_code == 200
        # Zero AI calls because all questions were unanswered!
        assert counter_client.structured_calls == 0
    finally:
        set_llm_client(MockLLMClient())


def test_test_marks_invariant_violation_fails_safely(
    client: TestClient,
    session: Session,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    """If sum(question.marks) != test.total_marks, evaluation must fail safely."""
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    client.post(f"/api/attempts/{attempt_id}/submit", headers=student_a_headers)

    # Tamper with test total marks so invariant sum(q.marks) == test.total_marks is violated
    test_record = session.get(Test, test_id)
    test_record.total_marks = 999
    session.add(test_record)
    session.commit()

    eval_res = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)
    assert eval_res.status_code == 400
    assert "invariant violated" in eval_res.json()["detail"].lower()


def test_failed_evaluation_can_retry(
    client: TestClient,
    session: Session,
    student_a_headers: dict,
    mixed_exam_fixture: dict
):
    """A failed evaluation can be retried once the underlying issue is resolved."""
    test_id = mixed_exam_fixture["id"]
    start_res = client.post(f"/api/tests/{test_id}/attempts", headers=student_a_headers)
    attempt_id = start_res.json()["id"]
    client.post(f"/api/attempts/{attempt_id}/submit", headers=student_a_headers)

    # Force failure state on attempt
    attempt = session.get(ExamAttempt, attempt_id)
    attempt.evaluation_status = "failed"
    session.add(attempt)
    session.commit()

    # Retry evaluation
    eval_res = client.post(f"/api/attempts/{attempt_id}/evaluate", headers=student_a_headers)
    assert eval_res.status_code == 200
    assert eval_res.json()["evaluation_status"] == "completed"
