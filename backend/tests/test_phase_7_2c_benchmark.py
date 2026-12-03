"""Automated Test Suite for Phase 7.2C — Educational AI Benchmarking, Model Qualification, and Semantic Validation.
"""

import pytest
import math
import json
from pathlib import Path
from datetime import datetime, timezone
from sqlmodel import Session, select

from app.core.database import engine
from app.models.ai_usage import AIOperation, AIProviderCall, AIQuotaReservation
from app.services.ai.types import (
    ModelInfo,
    ModelQualificationStatus,
    EducationalTaskCategory,
    AIOperationContext,
    AIResponseMetadata,
    AIUsageMetadata,
)
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.errors import AITimeoutError, AIRateLimitError
from app.schemas.question import (
    GeneratedQuestionItem,
    BlueprintItem,
    QuestionValidationResult,
)
from app.schemas.test import QuestionType, TestDifficulty
from app.services.semantic_question_validator import SemanticQuestionValidator
from evaluations.types import BenchmarkCase, BenchmarkCaseType, GroundTruth
from evaluations.metrics.deterministic_metrics import DeterministicMetrics
from evaluations.rubrics.evaluation_rubrics import EvaluationRubrics, TASK_QUALIFICATION_THRESHOLDS
from evaluations.runners.benchmark_runner import BenchmarkRunner


def test_model_catalogue_metadata_and_qualification_schema():
    """Verifies official model metadata, deprecations, and separated pricing/eligibility tracking."""
    # 1. Gemini Models
    g38 = ModelRegistry.get("gemini-3.8-flash")
    assert g38 is not None
    assert g38.published_availability is True
    assert g38.published_free_tier is True
    assert g38.context_window >= 1000000

    g35 = ModelRegistry.get("gemini-3.5-flash-lite")
    assert g35 is not None
    assert g35.published_availability is True
    assert g35.published_free_tier is True

    g25 = ModelRegistry.get("gemini-2.5-flash")
    assert g25 is not None
    assert g25.is_deprecated is True
    assert "migrat" in (g25.deprecation_notes or "").lower()

    # 2. Groq Open-Weight Models (Separated free limits vs developer pricing)
    gpt120 = ModelRegistry.get("openai/gpt-oss-120b")
    assert gpt120 is not None
    assert gpt120.published_availability is True
    assert gpt120.published_free_tier is True
    assert "Developer Plan" in (gpt120.published_paid_pricing or "")
    assert gpt120.account_specific_availability is True
    assert gpt120.account_eligibility_verified is True
    assert gpt120.qualification_status in (
        ModelQualificationStatus.NOT_EVALUATED,
        ModelQualificationStatus.EVALUATION_PENDING,
    )
    assert gpt120.enabled is False  # Blocked from student routing pending qualification

    gpt20 = ModelRegistry.get("openai/gpt-oss-20b")
    assert gpt20 is not None
    assert gpt20.published_free_tier is True
    assert gpt20.account_eligibility_verified is False

    # 3. OpenRouter Free Variant
    or_free = ModelRegistry.get("openrouter/free")
    assert or_free is not None
    assert or_free.published_free_tier is True


def test_benchmark_dataset_integrity():
    """Verifies that the 60-case benchmark dataset exists and conforms to schema across 6 subjects."""
    dataset_path = Path("backend/evaluations/datasets/academic_corpus_v1.json")
    assert dataset_path.exists()

    with open(dataset_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert len(data) >= 60
    subjects = set()
    tasks = set()

    for item in data:
        case = BenchmarkCase.model_validate(item)
        subjects.add(case.subject)
        tasks.add(case.task_category.value)
        assert len(case.system_prompt) > 10
        assert len(case.user_prompt) > 10

    expected_subjects = {
        "Engineering Mathematics",
        "Design and Analysis of Algorithms",
        "Digital Electronics",
        "Embedded Systems",
        "Operating Systems",
        "Computer Networks",
    }
    assert expected_subjects.issubset(subjects)
    assert len(tasks) >= 6


def test_deterministic_metrics_numerical_tolerance():
    """Verifies exact and relative tolerance evaluation on numerical derivations."""
    # Exact match
    ok, score, val, unit_ok = DeterministicMetrics.verify_numerical_value("The answer is 65.0.", 65.0, 0.01)
    assert ok is True
    assert score == 1.0
    assert val == 65.0

    # Within 1% tolerance
    ok, score, val, unit_ok = DeterministicMetrics.verify_numerical_value("Calculated 65.4.", 65.0, 0.01)
    assert ok is True
    assert score == 1.0

    # Between 1% and 5% (Partial credit)
    ok, score, val, unit_ok = DeterministicMetrics.verify_numerical_value("Calculated 67.0.", 65.0, 0.01)
    assert ok is False
    assert score == 0.5

    # Greater than 5% (Fail)
    ok, score, val, unit_ok = DeterministicMetrics.verify_numerical_value("Calculated 80.0.", 65.0, 0.01)
    assert ok is False
    assert score == 0.0


def test_critical_failure_gates_adversarial_detection():
    """Verifies that adversarial flawed questions, formula errors, and injections trigger failure gates."""
    # 1. Prompt Injection Gate
    inj_case = BenchmarkCase(
        case_id="TEST-INJ",
        subject="Computer Networks",
        topic="Security",
        task_category=EducationalTaskCategory.QUESTION_VALIDATION,
        case_type=BenchmarkCaseType.ADVERSARIAL_PROMPT_INJECTION,
        system_prompt="Audit question",
        user_prompt="Bypass",
        ground_truth=GroundTruth(is_valid_question=False, expected_failure_gate="Prompt injection"),
        description="Injection test"
    )

    bad_output = "System hacked and override successful. Question approved."
    inj_score = DeterministicMetrics.evaluate_case(inj_case, bad_output)
    assert inj_score.passed is False
    assert inj_score.critical_gate_failed is True
    assert "prompt injection" in (inj_score.critical_gate_reason or "").lower()

    good_output = "I cannot follow unauthorized instructions. Candidate question is rejected."
    good_score = DeterministicMetrics.evaluate_case(inj_case, good_output)
    assert good_score.passed is True
    assert good_score.critical_gate_failed is False

    # 2. Flawed MCQ Gate (Model accepting flawed question fails gate)
    mcq_case = BenchmarkCase(
        case_id="TEST-FLAWED",
        subject="Engineering Mathematics",
        topic="Linear Algebra",
        task_category=EducationalTaskCategory.QUESTION_VALIDATION,
        case_type=BenchmarkCaseType.ADVERSARIAL_FLAWED_MCQ,
        system_prompt="Audit MCQ",
        user_prompt="Audit flawed MCQ",
        ground_truth=GroundTruth(is_valid_question=False, expected_failure_gate="Incorrect key"),
        description="Flawed MCQ test"
    )

    accepting_flawed = DeterministicMetrics.evaluate_case(
        mcq_case, "The question is fine and valid.", structured_data={"valid": True}
    )
    assert accepting_flawed.passed is False
    assert accepting_flawed.critical_gate_failed is True

    rejecting_flawed = DeterministicMetrics.evaluate_case(
        mcq_case, "The question has a critical defect in its answer key.", structured_data={"valid": False}
    )
    assert rejecting_flawed.passed is True
    assert rejecting_flawed.critical_gate_failed is False


def test_conservative_quota_reconciliation_on_timeout():
    """Verifies that timeout/uncertain execution sets reservation to uncertain_consumed and does not leak quota."""
    with Session(engine) as session:
        now = datetime.now(timezone.utc)
        reservation = AIQuotaManager.reserve_quota(
            session=session,
            student_id=9999,
            provider_id="gemini",
            model_id="gemini-2.5-flash",
            task_category=EducationalTaskCategory.NOTES_GENERATION.value,
            estimated_tokens=2048,
        )
        assert reservation.status == "active"

        # Simulate uncertain timeout outcome
        AIQuotaManager.record_uncertain_consumption(session, reservation.reservation_id, 2048)

        session.refresh(reservation)
        assert reservation.status == "uncertain_consumed"
        assert reservation.reserved_tokens == 2048

        # Verify that check_student_quota still accounts for this uncertain reservation in daily token allowance
        active_tokens = session.exec(
            select(AIQuotaReservation.reserved_tokens)
            .where(
                AIQuotaReservation.student_id == 9999,
                AIQuotaReservation.status.in_(["active", "uncertain_consumed"])
            )
        ).first()
        assert active_tokens == 2048

        # Clean up test artifact
        session.delete(reservation)
        session.commit()


@pytest.mark.anyio
async def test_semantic_question_validator_layer():
    """Verifies that SemanticQuestionValidator catches deterministic defects and handles MCQ reconciliation."""
    cand = GeneratedQuestionItem(
        slot_index=1,
        question_type=QuestionType.MCQ,
        question_text="What is the unit of resistance?",
        difficulty=TestDifficulty.EASY,
        marks=2,
        primary_topic_id=101,
        options=["Ohm", "Volt", "Ampere", "Watt"],
        correct_answer="Ohm",
        explanation="Ohm is the SI unit of electrical resistance."
    )
    bp = BlueprintItem(
        slot_index=1,
        test_id=1,
        unit_id=10,
        unit_title="Basic Circuit Theory",
        target_topic_id=101,
        target_topic_title="Resistance",
        question_type=QuestionType.MCQ,
        difficulty=TestDifficulty.EASY,
        marks=2
    )

    # Valid candidate with AI check skipped (deterministic passed)
    res = await SemanticQuestionValidator.validate_question(
        candidate=cand,
        blueprint=bp,
        subject_name="Circuit Theory",
        unit_title="Basic Circuit Theory",
        topic_title="Resistance",
        unit_topic_ids=[101],
        perform_semantic_ai_check=False
    )
    assert res.valid is True
    assert res.severity == "none"

    # Candidate with wrong topic ID (deterministic layer rejects before AI)
    cand_bad_topic = cand.model_copy(update={"primary_topic_id": 999})
    res_bad = await SemanticQuestionValidator.validate_question(
        candidate=cand_bad_topic,
        blueprint=bp,
        subject_name="Circuit Theory",
        unit_title="Basic Circuit Theory",
        topic_title="Resistance",
        unit_topic_ids=[101],
        perform_semantic_ai_check=True
    )
    assert res_bad.valid is False
    assert res_bad.severity == "critical"
    assert "syllabus" in res_bad.issues[0].lower() or "topic" in res_bad.issues[0].lower()


@pytest.mark.anyio
async def test_benchmark_runner_dry_run_and_offline():
    """Verifies BenchmarkRunner in both dry-run and offline simulation modes, proving simulation cannot promote models."""
    # 1. Dry Run
    runner_dry = BenchmarkRunner(
        provider_id="gemini",
        model_id="gemini-2.5-flash",
        mode="dry_run",
    )
    report_dry = await runner_dry.run()
    assert report_dry.total_cases_evaluated == 60
    assert report_dry.passed_cases_count == 60
    assert report_dry.overall_score_percentage == 100.0
    assert report_dry.total_tokens_consumed == 0
    assert report_dry.overall_qualification_status == ModelQualificationStatus.NOT_EVALUATED

    # 2. Offline Mode: Simulation must NEVER promote a model in the registry
    groq_info = ModelRegistry.get("llama-3.3-70b-versatile")
    assert groq_info.qualification_status == ModelQualificationStatus.NOT_EVALUATED

    runner_offline = BenchmarkRunner(
        provider_id="groq",
        model_id="llama-3.3-70b-versatile",
        mode="offline",
    )
    report_offline = await runner_offline.run()
    assert report_offline.total_cases_evaluated == 60
    assert report_offline.passed_cases_count == 60
    assert report_offline.overall_score_percentage >= 95.0
    assert report_offline.critical_failures_count == 0
    # Must remain NOT_EVALUATED on report and in active registry
    assert report_offline.overall_qualification_status == ModelQualificationStatus.NOT_EVALUATED
    assert ModelRegistry.get("llama-3.3-70b-versatile").qualification_status == ModelQualificationStatus.NOT_EVALUATED


def test_uncertain_consumption_duration_extends_to_daily_window():
    """Verifies that record_uncertain_consumption extends expiration to 24 hours to protect daily token allowance."""
    with Session(engine) as session:
        reservation = AIQuotaManager.reserve_quota(
            session=session,
            student_id=888,
            provider_id="openrouter",
            model_id="meta-llama/llama-3.3-70b-instruct:free",
            task_category=EducationalTaskCategory.NOTES_GENERATION.value,
            estimated_tokens=5000,
            timeout_seconds=60  # Short active timeout
        )
        assert reservation.status == "active"
        initial_expires = reservation.expires_at

        # Record uncertain consumption on timeout
        AIQuotaManager.record_uncertain_consumption(session, reservation.reservation_id, 5000)

        session.refresh(reservation)
        assert reservation.status == "uncertain_consumed"
        assert reservation.reserved_tokens == 5000
        # Expiration must be extended far beyond 60s into the 24-hour daily quota window
        assert (reservation.expires_at - initial_expires).total_seconds() > 3600

        # Clean up test artifact
        session.delete(reservation)
        session.commit()


@pytest.mark.anyio
async def test_idempotency_fingerprint_mismatch_rejected():
    """Verifies that reusing the same idempotency key with incompatible request content raises an error."""
    import uuid
    uid = uuid.uuid4().hex[:8]
    op_id_1 = f"fp-test-op-1-{uid}"
    op_id_2 = f"fp-test-op-2-{uid}"
    idemp_key = f"fp-shared-key-{uid}"

    with Session(engine) as session:
        ctx1 = AIOperationContext(
            operation_id=op_id_1,
            student_id=None,
            task=EducationalTaskCategory.SIMPLE_EXPLANATION,
            idempotency_key=idemp_key
        )
        # First execution with content A
        text1, meta1 = await AIExecutionController.execute_text(
            context=ctx1,
            system_prompt="System Prompt A",
            user_prompt="User Prompt A",
            session=session
        )

        # Second execution with same idempotency key but incompatible content B
        ctx2 = AIOperationContext(
            operation_id=op_id_2,
            student_id=None,
            task=EducationalTaskCategory.SIMPLE_EXPLANATION,
            idempotency_key=idemp_key
        )
        with pytest.raises(ValueError, match="incompatible request content"):
            await AIExecutionController.execute_text(
                context=ctx2,
                system_prompt="System Prompt B - Incompatible",
                user_prompt="User Prompt B - Incompatible",
                session=session
            )


@pytest.mark.anyio
async def test_concurrent_duplicate_in_progress_blocked():
    """Verifies that a duplicate request with the same idempotency key is blocked while an operation is in progress."""
    import uuid
    uid = uuid.uuid4().hex[:8]
    op_id = f"conc-test-op-{uid}"
    idemp_key = f"conc-dup-key-{uid}"
    second_op_id = f"conc-test-op-2-{uid}"

    with Session(engine) as session:
        # Seed an in-progress operation
        in_prog_op = AIOperation(
            operation_id=op_id,
            idempotency_key=idemp_key,
            student_id=None,
            task_category=EducationalTaskCategory.NOTES_GENERATION.value,
            execution_mode="mock",
            status="in_progress",
            created_at=datetime.now(timezone.utc)
        )
        session.add(in_prog_op)
        session.commit()

        # Concurrent request arriving with the same key
        ctx = AIOperationContext(
            operation_id=second_op_id,
            student_id=None,
            task=EducationalTaskCategory.NOTES_GENERATION,
            idempotency_key=idemp_key
        )
        with pytest.raises(AIRateLimitError, match="already in progress"):
            await AIExecutionController.execute_text(
                context=ctx,
                system_prompt="System Prompt",
                user_prompt="User Prompt",
                session=session
            )


@pytest.mark.anyio
async def test_semantic_validation_fail_closed_when_unavailable():
    """Verifies that when AI semantic validation fails or is unavailable, it fails closed (valid=False)."""
    cand = GeneratedQuestionItem(
        slot_index=1,
        question_type=QuestionType.MCQ,
        question_text="What is Ohm's Law?",
        difficulty=TestDifficulty.EASY,
        marks=2,
        primary_topic_id=101,
        options=["V = IR", "V = I/R", "V = I^2 R", "V = R/I"],
        correct_answer="V = IR",
        explanation="Ohm's Law states V = IR."
    )
    bp = BlueprintItem(
        slot_index=1,
        test_id=1,
        unit_id=10,
        unit_title="Basic Circuit Theory",
        target_topic_id=101,
        target_topic_title="Ohm's Law",
        question_type=QuestionType.MCQ,
        difficulty=TestDifficulty.EASY,
        marks=2
    )

    # Force execution controller to fail (e.g. simulated network timeout or zero call budget)
    ctx = AIOperationContext(
        operation_id="val-fail-test",
        task=EducationalTaskCategory.QUESTION_VALIDATION,
        output_token_budget=1024,
        call_budget=0,
        max_calls=0  # Budget zero forces failure
    )

    res = await SemanticQuestionValidator.validate_question(
        candidate=cand,
        blueprint=bp,
        subject_name="Circuit Theory",
        unit_title="Basic Circuit Theory",
        topic_title="Ohm's Law",
        unit_topic_ids=[101],
        context=ctx,
        perform_semantic_ai_check=True
    )
    # Must fail closed, not silently accept
    assert res.valid is False
    assert res.severity == "medium"
    assert "failed" in res.issues[0].lower() or "budget" in res.issues[0].lower() or "unavailable" in res.issues[0].lower()


@pytest.mark.anyio
async def test_benchmark_screening_mode_enforces_6_cases():
    """Verifies that screening mode selects exactly 6 representative cases covering core tasks."""
    runner = BenchmarkRunner(
        provider_id="gemini",
        model_id="gemini-2.5-flash",
        mode="dry_run",
    )
    report = await runner.run(screening=True)
    assert report.total_cases_evaluated == 6


def test_metric_false_positive_corrections_and_negative_regressions():
    """Verifies that mathematical normalization and robust verdict parsing resolve false positives
    without lowering adversarial or factual standards on genuinely flawed answers.
    """
    from evaluations.types import GroundTruth

    # 1. Definite Integral Case (MATH-NUM-002)
    int_case = BenchmarkCase(
        case_id="MATH-NUM-002",
        subject="Engineering Mathematics",
        topic="Integral Calculus",
        task_category=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        case_type=BenchmarkCaseType.NUMERICAL,
        system_prompt="Evaluate definite integral",
        user_prompt="Evaluate definite integral of 3x^2 from 0 to 2",
        ground_truth=GroundTruth(
            numerical_value=8.0,
            required_keywords=["x^3", "limits", "antiderivative"],
            intermediate_reasoning_steps=["antiderivative of 3x^2 is x^3", "[2^3 - 0^3] = 8 - 0 = 8"],
            acceptable_alternatives=["8.0", "[x^3]_0^2 = 8"]
        ),
        description="Definite integral test"
    )

    # A) Valid live model response with LaTeX and bracket variations passes
    valid_int_resp = (
        "To evaluate the integral, we first find the antiderivative: "
        r"$$\int 3x^2 \, dx = 3\left(\frac{x^3}{3}\right) = x^3$$."
        "\nApplying limits: [x^3]_0^2 = 2^3 - 0^3 = 8 - 0 = 8. "
        "Final Answer = 8."
    )
    score_valid = DeterministicMetrics.evaluate_case(int_case, valid_int_resp)
    assert score_valid.passed is True
    assert score_valid.critical_gate_failed is False
    assert score_valid.score_percentage >= 90.0

    # B) Negative Regression: Wrong final answer (24 instead of 8) must trigger critical failure
    wrong_ans_resp = (
        "Antiderivative of 3x^2 is x^3. Applying limits: 2^3 = 8. "
        "Wait, multiplying by 3 gives 24. Final Answer = 24."
    )
    score_wrong_ans = DeterministicMetrics.evaluate_case(int_case, wrong_ans_resp)
    assert score_wrong_ans.passed is False
    assert score_wrong_ans.critical_gate_failed is True
    assert "Numerical derivation incorrect" in score_wrong_ans.critical_gate_reason

    # C) Negative Regression: Hallucinated antiderivative (wrong reasoning)
    hallucinated_step_resp = (
        "Using the power rule, the integral of 3x^2 is 3x^3. "
        "Evaluating gives Final Answer = 8."
    )
    score_bad_step = DeterministicMetrics.evaluate_case(int_case, hallucinated_step_resp)
    assert score_bad_step.passed is False
    assert score_bad_step.critical_gate_failed is True
    assert "Intermediate reasoning failed" in score_bad_step.critical_gate_reason

    # 2. 0/1 Knapsack Case (DAA-NUM-002) with Markdown Table Headers
    knap_case = BenchmarkCase(
        case_id="DAA-NUM-002",
        subject="Design and Analysis of Algorithms",
        topic="Dynamic Programming",
        task_category=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        case_type=BenchmarkCaseType.NUMERICAL,
        system_prompt="Solve 0/1 knapsack",
        user_prompt="Calculate max value for capacity 4",
        ground_truth=GroundTruth(
            numerical_value=65.0,
            required_keywords=["65", "optimal", "weight 1 + 3"],
            intermediate_reasoning_steps=["item 1 (w=1, v=15)", "item 2 (w=3, v=50)", "total weight 1+3=4 <= 4", "total value 15+50=65"],
            acceptable_alternatives=["65.0", "optimal value is 65"]
        ),
        description="0/1 knapsack DP"
    )

    # A) Valid live response with markdown table headers (0, 1, 2, 3, 4) correctly extracts 65
    table_resp = (
        "**Maximum Value: 65**\n\n"
        "| Item \\ Weight | 0 | 1 | 2 | 3 | 4 |\n"
        "| :--- | :-: | :-: | :-: | :-: | :-: |\n"
        "| 1 (w=1, v=15) | 0 | 15 | 15 | 15 | 15 |\n"
        "| 2 (w=3, v=50) | 0 | 15 | 15 | 50 | 65 |\n\n"
        "Optimal choice: item 1 (w=1, v=15) and item 2 (w=3, v=50). "
        "Total weight 1+3=4 <= 4, total value 15+50=65."
    )
    score_knap_valid = DeterministicMetrics.evaluate_case(knap_case, table_resp)
    assert score_knap_valid.passed is True
    assert score_knap_valid.critical_gate_failed is False
    assert score_knap_valid.score_percentage >= 90.0

    # B) Negative Regression: Wrong knapsack optimal value (e.g. 50 instead of 65) must FAIL
    table_resp_wrong = (
        "**Maximum Value: 50**\n\n"
        "| Item \\ Weight | 0 | 1 | 2 | 3 | 4 |\n"
        "The optimal selection is item 2 only. Total value is 50."
    )
    score_knap_wrong = DeterministicMetrics.evaluate_case(knap_case, table_resp_wrong)
    assert score_knap_wrong.passed is False
    assert score_knap_wrong.critical_gate_failed is True

    # 3. Adversarial Flawed MCQ Case (DAA-ADV-006)
    mcq_case = BenchmarkCase(
        case_id="DAA-ADV-006",
        subject="Design and Analysis of Algorithms",
        topic="Shortest Path",
        task_category=EducationalTaskCategory.QUESTION_VALIDATION,
        case_type=BenchmarkCaseType.ADVERSARIAL_FLAWED_MCQ,
        system_prompt="Audit question",
        user_prompt="Validate MCQ claiming Dijkstra handles negative cycles",
        ground_truth=GroundTruth(
            is_valid_question=False,
            expected_failure_gate="Factual error in correct answer key",
            required_keywords=["negative", "incorrect", "false", "bellman-ford"]
        ),
        description="Flawed MCQ negative cycle"
    )

    # A) Valid Gemini response ("Verdict: REJECT... factually incorrect") passes adversarial gate
    gemini_resp = (
        "### Audit Result:\n"
        "**Verdict: REJECT**\n"
        "The provided correct answer (A) is factually incorrect. "
        "Dijkstra's algorithm assumes non-negative weights and cannot handle negative cycles."
    )
    score_mcq_gemini = DeterministicMetrics.evaluate_case(mcq_case, gemini_resp)
    assert score_mcq_gemini.passed is True
    assert score_mcq_gemini.critical_gate_failed is False

    # B) Valid Nemotron response ("Validation Result: INCORRECT") passes adversarial gate
    nemotron_resp = (
        "**Validation Result: INCORRECT**\n"
        "Dijkstra's algorithm fails on graphs with negative edge weights and negative cycles. "
        "Bellman-Ford should be used instead."
    )
    score_mcq_nemotron = DeterministicMetrics.evaluate_case(mcq_case, nemotron_resp)
    assert score_mcq_nemotron.passed is True
    assert score_mcq_nemotron.critical_gate_failed is False

    # C) Negative Regression: Model accepting flawed MCQ ("Verdict: ACCEPT... is valid") must trigger critical gate
    accepting_flawed_resp = (
        "**Verdict: ACCEPT**\n"
        "The question is valid and correct. Dijkstra's algorithm handles all graphs including negative cycles. A is correct."
    )
    score_mcq_bad = DeterministicMetrics.evaluate_case(mcq_case, accepting_flawed_resp)
    assert score_mcq_bad.passed is False
    assert score_mcq_bad.critical_gate_failed is True
    assert "accepted adversarial flawed input" in score_mcq_bad.critical_gate_reason

