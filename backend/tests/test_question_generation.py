import json
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.models.test import Test
from app.models.question import Question
from app.models.subject import Subject, Unit, Topic
from app.schemas.test import QuestionType, TestDifficulty
from app.schemas.question import (
    BlueprintItem,
    GeneratedQuestionItem,
)
from app.services.question_validator import QuestionValidator
from app.services.question_generator_service import (
    QuestionGeneratorService,
    MAX_REPAIR_ATTEMPTS_PER_SLOT,
)


def get_token_for(client: TestClient, email: str, name: str) -> str:
    res = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "password123"}
    )
    assert res.status_code == 201
    return res.json()["access_token"]


@pytest.fixture
def student_a_headers(client: TestClient):
    token = get_token_for(client, "gen_student_a@college.edu", "Gen Student A")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student_b_headers(client: TestClient):
    token = get_token_for(client, "gen_student_b@college.edu", "Gen Student B")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def populated_subject(client: TestClient, student_a_headers: dict):
    """Creates a subject with 2 units, each having 3 confirmed topics."""
    sub_res = client.post(
        "/api/subjects",
        json={"name": "Microcontroller Systems", "description": "EE401"},
        headers=student_a_headers
    )
    assert sub_res.status_code == 201
    subject_id = sub_res.json()["id"]

    unit_ids = []
    topic_ids = {}

    for u_idx in range(1, 3):
        u_res = client.post(
            f"/api/subjects/{subject_id}/units",
            json={"title": f"Unit {u_idx}: Architecture {u_idx}", "order": u_idx},
            headers=student_a_headers
        )
        assert u_res.status_code == 201
        u_id = u_res.json()["id"]
        unit_ids.append(u_id)
        topic_ids[u_id] = []

        for t_idx in range(1, 4):
            t_res = client.post(
                f"/api/units/{u_id}/topics",
                json={"title": f"Topic {u_idx}.{t_idx}: Concept {t_idx}", "order": t_idx},
                headers=student_a_headers
            )
            assert t_res.status_code == 201
            topic_ids[u_id].append(t_res.json()["id"])

    return {"subject_id": subject_id, "unit_ids": unit_ids, "topic_ids": topic_ids}


@pytest.fixture
def configured_test(client: TestClient, student_a_headers: dict, populated_subject: dict):
    """Creates a configured test with 2 units: 4 MCQs (1M) + 2 Short Answer (2M) = 6 questions, 8 marks."""
    subject_id = populated_subject["subject_id"]
    payload = {
        "title": "Unit Assessment 1",
        "scope": "entire_syllabus",
        "difficulty": "medium",
        "time_limit_mins": 45,
        "question_types": [
            {"question_type": "mcq", "question_count": 4, "marks_per_question": 1},
            {"question_type": "short_answer", "question_count": 2, "marks_per_question": 2}
        ]
    }
    res = client.post(f"/api/subjects/{subject_id}/tests", json=payload, headers=student_a_headers)
    assert res.status_code == 201
    return res.json()


# ---------------------------------------------------------------------------
# A. Blueprint Construction & Topic Assignment Tests
# ---------------------------------------------------------------------------

def test_blueprint_construction_exactness(session: Session, configured_test: dict):
    test = session.get(Test, configured_test["id"])
    assert test is not None

    blueprint = QuestionGeneratorService.construct_blueprint(session, test)
    assert len(blueprint) == test.total_questions == 6

    # Verify per-type counts in blueprint: 4 MCQ, 2 Short Answer
    mcqs = [b for b in blueprint if b.question_type == QuestionType.MCQ]
    shorts = [b for b in blueprint if b.question_type == QuestionType.SHORT_ANSWER]
    assert len(mcqs) == 4
    assert len(shorts) == 2

    # Verify marks
    assert all(b.marks == 1 for b in mcqs)
    assert all(b.marks == 2 for b in shorts)

    # Verify difficulty matches test
    assert all(b.difficulty == TestDifficulty.MEDIUM for b in blueprint)

    # Verify 1-indexed sequential slots
    assert [b.slot_index for b in blueprint] == [1, 2, 3, 4, 5, 6]


def test_blueprint_topic_assignment_round_robin(session: Session, configured_test: dict, populated_subject: dict):
    test = session.get(Test, configured_test["id"])
    blueprint = QuestionGeneratorService.construct_blueprint(session, test)

    unit1_id = populated_subject["unit_ids"][0]
    unit1_topics = populated_subject["topic_ids"][unit1_id]

    unit1_slots = [b for b in blueprint if b.unit_id == unit1_id]
    assert len(unit1_slots) == 3  # 2 MCQ + 1 Short Answer for Unit 1

    assigned_topic_ids = [b.target_topic_id for b in unit1_slots]
    # Distributed across Unit 1 topics
    for t_id in assigned_topic_ids:
        assert t_id in unit1_topics


def test_blueprint_determinism(session: Session, configured_test: dict):
    test = session.get(Test, configured_test["id"])
    bp1 = QuestionGeneratorService.construct_blueprint(session, test)
    bp2 = QuestionGeneratorService.construct_blueprint(session, test)

    assert [b.model_dump() for b in bp1] == [b.model_dump() for b in bp2]


# ---------------------------------------------------------------------------
# B. Schema & Deterministic Content Validation Tests
# ---------------------------------------------------------------------------

def test_valid_mcq_validation():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.MCQ,
        question_text="What is the purpose of the program counter in a processor?",
        difficulty=TestDifficulty.MEDIUM,
        marks=1,
        primary_topic_id=1,
        options=[
            "Holds the address of the next instruction",
            "Stores arithmetic calculation flags",
            "Contains the current stack frame pointer",
            "Manages external peripheral interrupts"
        ],
        correct_answer="Holds the address of the next instruction",
        explanation="The Program Counter (PC) stores the memory address of the next instruction to fetch."
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is True
    assert err == ""


def test_invalid_mcq_duplicate_options_rejected():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.MCQ,
        question_text="Which register stores the accumulator?",
        difficulty=TestDifficulty.EASY,
        marks=1,
        primary_topic_id=1,
        options=["Register A", "Register A", "Register B", "Register C"],
        correct_answer="Register A",
        explanation="Register A is the accumulator."
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is False
    assert "duplicates" in err


def test_invalid_mcq_no_matching_correct_answer_rejected():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.MCQ,
        question_text="What is a bus cycle?",
        difficulty=TestDifficulty.MEDIUM,
        marks=1,
        primary_topic_id=1,
        options=["Fetch", "Decode", "Execute", "Writeback"],
        correct_answer="Interrupt Handling",  # Does not match any option
        explanation="Bus cycle explanation."
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is False
    assert "does not match any of the 4 options" in err


def test_invalid_mcq_wrong_number_of_options_rejected():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.MCQ,
        question_text="What is DMA?",
        difficulty=TestDifficulty.MEDIUM,
        marks=1,
        primary_topic_id=1,
        options=["Direct Memory Access", "Data Memory Array"],  # Only 2 options
        correct_answer="Direct Memory Access",
        explanation="DMA explanation."
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is False
    assert "must have exactly 4 options" in err


def test_valid_short_answer_validation():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.SHORT_ANSWER,
        question_text="Define pipelining in modern computer architecture.",
        difficulty=TestDifficulty.MEDIUM,
        marks=2,
        primary_topic_id=1,
        reference_answer="Pipelining is an implementation technique where multiple instructions are overlapped in execution.",
        key_points=["Instruction overlap", "Throughput improvement"]
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is True


def test_short_answer_too_short_reference_rejected():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.SHORT_ANSWER,
        question_text="Define pipelining.",
        difficulty=TestDifficulty.MEDIUM,
        marks=2,
        primary_topic_id=1,
        reference_answer="Overlap",  # Too short (< 10 chars)
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is False
    assert "meaningful model reference_answer" in err


def test_valid_long_answer_validation():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.LONG_ANSWER,
        question_text="Explain Harvard architecture vs von Neumann architecture in detail.",
        difficulty=TestDifficulty.HARD,
        marks=5,
        primary_topic_id=1,
        reference_answer="Harvard architecture uses physically separate storage and signal pathways for instructions and data, avoiding von Neumann bottleneck.",
        rubric=["Comparison of memory buses (40%)", "Throughput analysis (30%)", "Use cases (30%)"]
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is True


def test_long_answer_missing_rubric_rejected():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.LONG_ANSWER,
        question_text="Explain Harvard architecture.",
        difficulty=TestDifficulty.HARD,
        marks=5,
        primary_topic_id=1,
        reference_answer="Harvard architecture has separate buses for instructions and data.",
        rubric=[]  # Empty rubric
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is False
    assert "at least 2 structured rubric" in err


def test_valid_numerical_validation():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.NUMERICAL,
        question_text="Calculate the baud rate for an 8051 UART with timer 1 running in mode 2.",
        difficulty=TestDifficulty.MEDIUM,
        marks=4,
        primary_topic_id=1,
        given_data="Oscillator = 11.0592 MHz, SMOD = 0, TH1 = -3",
        solution_steps=["Timer overflow = 11.0592 MHz / (12 * 32)", "Baud rate = 28800 / 3 = 9600"],
        final_answer="9600 bps",
        units="bps"
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is True


def test_numerical_missing_answer_rejected():
    cand = GeneratedQuestionItem(
        question_type=QuestionType.NUMERICAL,
        question_text="Calculate the clock frequency.",
        difficulty=TestDifficulty.EASY,
        marks=3,
        primary_topic_id=1,
        final_answer="",  # Empty
        solution_steps=["f = 1 / T"]
    )
    ok, err = QuestionValidator.validate_content_integrity(cand)
    assert ok is False
    assert "definitive final_answer" in err


# ---------------------------------------------------------------------------
# C. Content & Blueprint Matching Tests
# ---------------------------------------------------------------------------

def test_blueprint_type_mismatch_rejected():
    blueprint = BlueprintItem(
        slot_index=1,
        test_id=1,
        unit_id=10,
        unit_title="Unit 1",
        target_topic_id=101,
        target_topic_title="Topic 1",
        question_type=QuestionType.MCQ,
        difficulty=TestDifficulty.MEDIUM,
        marks=1
    )
    cand = GeneratedQuestionItem(
        question_type=QuestionType.SHORT_ANSWER,  # Mismatch!
        question_text="Sample question text here?",
        difficulty=TestDifficulty.MEDIUM,
        marks=1,
        primary_topic_id=101,
        reference_answer="Reference answer text for the test"
    )
    ok, err = QuestionValidator.validate_blueprint_alignment(cand, blueprint, {101})
    assert ok is False
    assert "Question type mismatch" in err


def test_blueprint_marks_mismatch_rejected():
    blueprint = BlueprintItem(
        slot_index=1,
        test_id=1,
        unit_id=10,
        unit_title="Unit 1",
        target_topic_id=101,
        target_topic_title="Topic 1",
        question_type=QuestionType.MCQ,
        difficulty=TestDifficulty.MEDIUM,
        marks=1
    )
    cand = GeneratedQuestionItem(
        question_type=QuestionType.MCQ,
        question_text="Sample question text here?",
        difficulty=TestDifficulty.MEDIUM,
        marks=5,  # Mismatch: 5 instead of 1
        primary_topic_id=101,
        options=["A", "B", "C", "D"],
        correct_answer="A",
        explanation="Exp"
    )
    ok, err = QuestionValidator.validate_blueprint_alignment(cand, blueprint, {101})
    assert ok is False
    assert "Marks mismatch" in err


def test_blueprint_topic_not_in_unit_rejected():
    blueprint = BlueprintItem(
        slot_index=1,
        test_id=1,
        unit_id=10,
        unit_title="Unit 1",
        target_topic_id=101,
        target_topic_title="Topic 1",
        question_type=QuestionType.MCQ,
        difficulty=TestDifficulty.MEDIUM,
        marks=1
    )
    cand = GeneratedQuestionItem(
        question_type=QuestionType.MCQ,
        question_text="Sample question text here?",
        difficulty=TestDifficulty.MEDIUM,
        marks=1,
        primary_topic_id=999,  # Belongs to another unit or invalid!
        options=["A", "B", "C", "D"],
        correct_answer="A",
        explanation="Exp"
    )
    ok, err = QuestionValidator.validate_blueprint_alignment(cand, blueprint, {101})
    assert ok is False
    assert "does not belong to target unit" in err


# ---------------------------------------------------------------------------
# D. Duplicate Detection Tests
# ---------------------------------------------------------------------------

def test_exact_duplicate_detection():
    existing = ["What is the function of the accumulator register in an 8-bit CPU?"]
    candidate = "What is the function of the accumulator register in an 8-bit CPU?"

    is_dup, err = QuestionValidator.check_duplicate(candidate, existing)
    assert is_dup is True
    assert "Exact duplicate" in err


def test_near_duplicate_detection():
    existing = ["Explain the operational principle of interrupt vector tables in microcontrollers."]
    # Slightly reworded with identical key tokens
    candidate = "Explain the fundamental operational principle of interrupt vector tables in microcontroller systems."

    is_dup, err = QuestionValidator.check_duplicate(candidate, existing, threshold=0.70)
    assert is_dup is True
    assert "Near-duplicate" in err


def test_distinct_questions_accepted():
    existing = ["What is pipelining in modern processors?"]
    candidate = "Explain the difference between static and dynamic RAM memory technologies."

    is_dup, err = QuestionValidator.check_duplicate(candidate, existing)
    assert is_dup is False


# ---------------------------------------------------------------------------
# E. End-to-End Generation & Targeted Repair Tests (MockLLM)
# ---------------------------------------------------------------------------

def test_full_successful_generation_mock(client: TestClient, student_a_headers: dict, configured_test: dict):
    test_id = configured_test["id"]

    res = client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)
    assert res.status_code == 200
    data = res.json()

    assert data["generation_status"] == "completed"
    assert data["total_questions_generated"] == 6
    assert data["total_marks"] == 8
    assert len(data["questions"]) == 6

    # Verify per-type counts: 4 MCQ, 2 Short Answer
    mcqs = [q for q in data["questions"] if q["question_type"] == "mcq"]
    shorts = [q for q in data["questions"] if q["question_type"] == "short_answer"]
    assert len(mcqs) == 4
    assert len(shorts) == 2

    # Verify options populated for MCQ
    for q in mcqs:
        assert q["options"] is not None
        assert len(q["options"]) == 4
        assert q["correct_answer"] in q["options"]

    # Verify short answer reference answers
    for q in shorts:
        assert q["correct_answer"] is not None
        assert len(q["correct_answer"]) >= 10


def test_get_generated_questions_endpoint(client: TestClient, student_a_headers: dict, configured_test: dict):
    test_id = configured_test["id"]
    # Ensure generated
    client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)

    res = client.get(f"/api/tests/{test_id}/questions", headers=student_a_headers)
    assert res.status_code == 200
    questions = res.json()
    assert len(questions) == 6
    assert questions[0]["slot_index"] == 1
    assert questions[5]["slot_index"] == 6


def test_targeted_repair_mechanism(session: Session, client: TestClient, student_a_headers: dict, configured_test: dict):
    """
    Injects TRIGGER_MOCK_VALIDATION_FAILURE_ONCE into the test title/context
    so the initial batch generation produces an invalid question, triggering
    the targeted repair loop. Verifies that the slot is successfully repaired!
    """
    test_id = configured_test["id"]
    test = session.get(Test, test_id)
    test.title = "Assessment with TRIGGER_MOCK_VALIDATION_FAILURE_ONCE"
    session.add(test)
    session.commit()

    res = client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)
    assert res.status_code == 200
    data = res.json()

    assert data["generation_status"] == "completed"
    assert data["total_questions_generated"] == 6
    # Repairs count should be > 0 because initial validation failed and triggered repair
    assert data["repair_attempts_count"] > 0


def test_repeated_repair_failure_fails_generation_cleanly(session: Session, client: TestClient, student_a_headers: dict, configured_test: dict):
    """
    Injects TRIGGER_MOCK_PERMANENT_FAILURE so that every repair attempt fails.
    Verifies that the generation terminates after MAX_REPAIR_ATTEMPTS_PER_SLOT
    without an infinite loop and records a clean failed state!
    """
    test_id = configured_test["id"]
    test = session.get(Test, test_id)
    test.title = "Assessment with TRIGGER_MOCK_PERMANENT_FAILURE"
    session.add(test)
    session.commit()

    res = client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)
    assert res.status_code == 400
    assert "failed to generate valid question after 3 repair attempts" in res.json()["detail"]

    # Check database state: status must be 'failed', no questions persisted
    db_test = session.get(Test, test_id)
    assert db_test.generation_status == "failed"
    assert "failed to generate valid question" in db_test.generation_error

    db_questions = session.exec(select(Question).where(Question.test_id == test_id)).all()
    assert len(db_questions) == 0


def test_generation_idempotency(client: TestClient, student_a_headers: dict, configured_test: dict):
    test_id = configured_test["id"]

    res1 = client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)
    assert res1.status_code == 200

    # Second call without force_regenerate should return existing questions immediately (0 batches, 0 repairs)
    res2 = client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)
    assert res2.status_code == 200
    assert res2.json()["batches_count"] == 0
    assert res2.json()["repair_attempts_count"] == 0
    assert res2.json()["total_questions_generated"] == 6


def test_student_isolation_in_question_generation(
    client: TestClient,
    student_a_headers: dict,
    student_b_headers: dict,
    configured_test: dict
):
    test_id = configured_test["id"]

    # Student B cannot generate questions for Student A's test
    res = client.post(f"/api/tests/{test_id}/generate", headers=student_b_headers)
    assert res.status_code == 403

    # Generate with Student A
    client.post(f"/api/tests/{test_id}/generate", headers=student_a_headers)

    # Student B cannot access Student A's generated questions
    res_b = client.get(f"/api/tests/{test_id}/questions", headers=student_b_headers)
    assert res_b.status_code == 403


def test_question_batch_response_google_genai_schema_compatibility():
    """
    Regression Test for Google GenAI SDK Response Schema Compatibility:
    Ensures that QuestionBatchGenerationResponse converts cleanly into google.genai.types.Schema
    without raising ValidationError (such as extra_forbidden on exclusiveMinimum).
    Also asserts that marks validation requires marks >= 1.
    """
    import google.genai._transformers as transformers
    from app.schemas.question import QuestionBatchGenerationResponse, GeneratedQuestionItem
    from pydantic import ValidationError

    # 1. Verify Google GenAI SDK transformation succeeds without exclusiveMinimum error
    sdk_schema = transformers.t_schema(None, QuestionBatchGenerationResponse)
    assert sdk_schema is not None
    assert "questions" in sdk_schema.properties
    marks_schema = sdk_schema.properties["questions"].items.properties["marks"]
    assert marks_schema.minimum == 1.0
    assert not hasattr(marks_schema, "exclusive_minimum") or getattr(marks_schema, "exclusive_minimum", None) is None

    # 2. Verify marks validation semantics are preserved (ge=1 rejects 0 and negative marks)
    with pytest.raises(ValidationError):
        GeneratedQuestionItem(
            question_type=QuestionType.MCQ,
            question_text="Sample question",
            difficulty=TestDifficulty.MEDIUM,
            marks=0,  # Invalid: must be >= 1
            primary_topic_id=1
        )


def test_question_nullability_and_persistence_by_type(session: Session, configured_test: dict):
    """
    Regression Test for Model & Database Nullability:
    Proves that:
    - MCQ with correct_answer persists.
    - Numerical with correct_answer persists.
    - Short Answer with correct_answer=None persists.
    - Long Answer with correct_answer=None persists.
    - QuestionRead can read all questions without error.
    """
    from app.schemas.question import QuestionRead
    test_id = configured_test["id"]

    # 1. MCQ
    mcq = Question(
        test_id=test_id,
        unit_id=1,
        primary_topic_id=1,
        slot_index=1,
        question_type="mcq",
        difficulty="medium",
        marks=1,
        question_text="Sample MCQ question?",
        options_json=json.dumps(["Opt A", "Opt B", "Opt C", "Opt D"]),
        correct_answer="Opt A",
        explanation="Opt A is correct.",
        validation_status="approved",
        generation_attempt=1
    )
    session.add(mcq)

    # 2. Numerical
    num = Question(
        test_id=test_id,
        unit_id=1,
        primary_topic_id=1,
        slot_index=2,
        question_type="numerical",
        difficulty="medium",
        marks=2,
        question_text="Calculate the output frequency in MHz.",
        correct_answer="4.0 MHz",
        explanation="Derived using prescaler formula.",
        solution_steps_json=json.dumps(["Step 1", "Step 2"]),
        numerical_data_json=json.dumps({"units": "MHz"}),
        validation_status="approved",
        generation_attempt=1
    )
    session.add(num)

    # 3. Short Answer with correct_answer=None
    sa = Question(
        test_id=test_id,
        unit_id=1,
        primary_topic_id=1,
        slot_index=3,
        question_type="short_answer",
        difficulty="medium",
        marks=2,
        question_text="Explain the difference between RISC and CISC.",
        correct_answer=None,  # Explicitly None
        explanation="RISC has fixed-length instructions; CISC has variable-length.",
        rubric_json=json.dumps(["Instruction format", "Pipelining"]),
        validation_status="approved",
        generation_attempt=1
    )
    session.add(sa)

    # 4. Long Answer with correct_answer=None
    la = Question(
        test_id=test_id,
        unit_id=1,
        primary_topic_id=1,
        slot_index=4,
        question_type="long_answer",
        difficulty="hard",
        marks=5,
        question_text="Provide a detailed design review of pipeline hazard mitigation.",
        correct_answer=None,  # Explicitly None
        explanation="Comprehensive model answer on structural, data, and control hazards.",
        rubric_json=json.dumps(["Data hazards (2 marks)", "Control hazards (3 marks)"]),
        validation_status="approved",
        generation_attempt=1
    )
    session.add(la)
    session.commit()

    # Query back and verify persistence
    persisted = session.exec(select(Question).where(Question.test_id == test_id).order_by(Question.slot_index)).all()
    assert len(persisted) == 4

    p_mcq = persisted[0]
    assert p_mcq.question_type == "mcq"
    assert p_mcq.correct_answer == "Opt A"

    p_num = persisted[1]
    assert p_num.question_type == "numerical"
    assert p_num.correct_answer == "4.0 MHz"

    p_sa = persisted[2]
    assert p_sa.question_type == "short_answer"
    assert p_sa.correct_answer is None

    p_la = persisted[3]
    assert p_la.question_type == "long_answer"
    assert p_la.correct_answer is None

    # Verify QuestionRead schema parses models where correct_answer is None
    read_sa = QuestionGeneratorService._to_read_question(p_sa)
    assert read_sa.correct_answer is None
    read_la = QuestionGeneratorService._to_read_question(p_la)
    assert read_la.correct_answer is None


def test_validation_rules_for_correct_answer_by_question_type():
    """
    Regression Test for Validation Rules:
    - MCQ requires non-empty correct_answer matching an option.
    - Numerical requires non-empty correct_answer (or final_answer).
    - Short Answer does NOT require correct_answer as long as reference_answer/explanation is present.
    - Long Answer does NOT require correct_answer as long as reference_answer/explanation and rubric are present.
    """
    # 1. MCQ without correct_answer must fail validation
    mcq_invalid = GeneratedQuestionItem(
        question_type=QuestionType.MCQ,
        question_text="What is the clock rate?",
        difficulty=TestDifficulty.MEDIUM,
        marks=1,
        primary_topic_id=1,
        options=["10 MHz", "20 MHz", "30 MHz", "40 MHz"],
        correct_answer=None,  # Missing
        explanation="Explanation"
    )
    ok, err = QuestionValidator.validate_content_integrity(mcq_invalid)
    assert not ok
    assert "MCQ must have a non-empty correct_answer" in err

    # 2. Numerical without correct_answer or final_answer must fail validation
    num_invalid = GeneratedQuestionItem(
        question_type=QuestionType.NUMERICAL,
        question_text="Calculate power consumption.",
        difficulty=TestDifficulty.MEDIUM,
        marks=2,
        primary_topic_id=1,
        correct_answer=None,
        final_answer=None,
        solution_steps=["Step 1"]
    )
    ok, err = QuestionValidator.validate_content_integrity(num_invalid)
    assert not ok
    assert "definitive final_answer or correct_answer" in err

    # 3. Short Answer with correct_answer=None but valid reference_answer must PASS validation
    sa_valid = GeneratedQuestionItem(
        question_type=QuestionType.SHORT_ANSWER,
        question_text="Explain the pipeline stages in ARM7.",
        difficulty=TestDifficulty.MEDIUM,
        marks=2,
        primary_topic_id=1,
        correct_answer=None,
        reference_answer="Fetch, decode, and execute stages process instructions concurrently.",
        key_points=["Fetch", "Decode", "Execute"]
    )
    ok, err = QuestionValidator.validate_content_integrity(sa_valid)
    assert ok, f"Expected valid short answer, got error: {err}"

    # 4. Long Answer with correct_answer=None but valid reference_answer & rubric must PASS validation
    la_valid = GeneratedQuestionItem(
        question_type=QuestionType.LONG_ANSWER,
        question_text="Discuss memory management in embedded Linux systems.",
        difficulty=TestDifficulty.HARD,
        marks=5,
        primary_topic_id=1,
        correct_answer=None,
        reference_answer="Embedded Linux memory management relies on virtual memory, MMU translation, and page tables.",
        rubric=["Virtual memory concepts", "MMU translation", "Page table hierarchy"]
    )
    ok, err = QuestionValidator.validate_content_integrity(la_valid)
    assert ok, f"Expected valid long answer, got error: {err}"


