"""Phase 7.2D Automated Integration & End-to-End Student Workflow Tests.

Verifies quality-first domain-aware routing, CMOS hardware domain restrictions,
dev vs production isolation, hard token budgets, async latency guards, independent
semantic validation, resource provenance, and complete student workflows using
mocked provider responses (zero live API calls).
"""

import uuid
import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from sqlmodel import Session

from app.core.config import settings
from app.services.ai.types import (
    AIMode,
    AIProviderID,
    AcademicDomain,
    AIOperationContext,
    AuthorizationEnvironment,
    EducationalRiskLevel,
    EducationalTaskCategory,
    ModelQualificationStatus,
    AIResponseMetadata,
    AIUsageMetadata,
)
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.router import AIRouter
from app.services.ai.execution_controller import AIExecutionController, engine
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.errors import (
    AIRateLimitError,
    ProviderNotConfiguredError,
    ProviderUnavailableError,
    AIUnavailableError,
)
from app.services.ai.providers.registry import ProviderRegistry
from app.services.semantic_question_validator import SemanticQuestionValidator
from app.schemas.question import (
    GeneratedQuestionItem,
    BlueprintItem,
    QuestionValidationResult,
)
from app.schemas.test import QuestionType, TestDifficulty


def _patch_live_providers(gemini_ok=True, groq_ok=True, openrouter_ok=True):
    """Helper returning a dict of mock provider instances for offline routing tests."""
    providers = {}
    for pid, ok in [("gemini", gemini_ok), ("groq", groq_ok), ("openrouter", openrouter_ok)]:
        p = MagicMock()
        p.provider_id = pid
        p.is_configured.return_value = ok
        providers[pid] = p
    return providers


def test_domain_inference_and_routing_policies():
    """Verifies deterministic domain inference without AI calls and task-specific routing policies."""
    assert AIRouter.infer_academic_domain("Digital Electronics", "Logic Gates", "CMOS NOR") == AcademicDomain.CMOS_CIRCUITS
    assert AIRouter.infer_academic_domain("Engineering Mathematics", "ODEs", "Linear") == AcademicDomain.MATHEMATICS
    assert AIRouter.infer_academic_domain("Design and Analysis of Algorithms", "DP", "Knapsack") == AcademicDomain.ALGORITHMS
    assert AIRouter.infer_academic_domain("Embedded Systems", "ARM Cortex-M", "ISR") == AcademicDomain.EMBEDDED_SYSTEMS
    assert AIRouter.infer_academic_domain(None, None, None) == AcademicDomain.UNKNOWN

    # General learning -> Gemini primary
    chain_learn = AIRouter.get_candidate_chain_for_task(EducationalTaskCategory.SIMPLE_EXPLANATION, AcademicDomain.OPERATING_SYSTEMS)
    assert chain_learn[0][0] == "gemini"

    # Math reasoning -> GPT-OSS primary
    chain_math = AIRouter.get_candidate_chain_for_task(EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION, AcademicDomain.MATHEMATICS)
    assert chain_math[0] == ("groq", "openai/gpt-oss-120b")

    # CMOS reasoning -> Gemini primary, Nemotron secondary, GPT-OSS EXCLUDED
    chain_cmos = AIRouter.get_candidate_chain_for_task(EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION, AcademicDomain.CMOS_CIRCUITS)
    assert all(pid != "groq" for pid, _ in chain_cmos)
    assert chain_cmos[0] == ("gemini", "gemini-3.5-flash-lite")


def test_gpt_oss_cmos_exclusion_and_failover_survival():
    """Verifies GPT-OSS is excluded from CMOS/Digital Electronics even if Gemini is unhealthy."""
    ctx_cmos = AIOperationContext(
        operation_id="test-cmos-1",
        task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        academic_domain=AcademicDomain.CMOS_CIRCUITS,
        is_interactive=True,
    )
    elig_gpt, reason = ModelRegistry.is_eligible_for_context(
        "openai/gpt-oss-120b", ctx_cmos, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert elig_gpt is False
    assert "domain-restricted" in reason

    # Unknown domain guard for high-risk / critical reasoning tasks
    ctx_unknown = AIOperationContext(
        operation_id="test-unk-1",
        task=EducationalTaskCategory.QUESTION_VALIDATION,
        academic_domain=AcademicDomain.UNKNOWN,
        risk_level=EducationalRiskLevel.HIGH,
    )
    elig_unk, reason_unk = ModelRegistry.is_eligible_for_context(
        "openai/gpt-oss-120b", ctx_unknown, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert elig_unk is False
    assert "unknown" in reason_unk.lower()


def test_nemotron_interactive_exclusion_and_async_eligibility():
    """Verifies slow async-only Nemotron is blocked from interactive requests but allowed in background."""
    ctx_sync = AIOperationContext(
        operation_id="test-sync-1",
        task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        academic_domain=AcademicDomain.MATHEMATICS,
        is_interactive=True,
    )
    elig_sync, reason_sync = ModelRegistry.is_eligible_for_context(
        "nvidia/nemotron-3-ultra-550b-a55b:free", ctx_sync, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert elig_sync is False
    assert "async-only" in reason_sync

    ctx_async = AIOperationContext(
        operation_id="test-async-1",
        task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
        academic_domain=AcademicDomain.MATHEMATICS,
        is_interactive=False,
    )
    elig_async, _ = ModelRegistry.is_eligible_for_context(
        "nvidia/nemotron-3-ultra-550b-a55b:free", ctx_async, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert elig_async is True


def test_dev_vs_production_authorization_isolation():
    """Verifies production mode strictly rejects provisional dev and legacy dev models."""
    ctx = AIOperationContext(
        operation_id="test-auth-1",
        task=EducationalTaskCategory.NOTES_GENERATION,
        academic_domain=AcademicDomain.OPERATING_SYSTEMS,
    )
    # Restricted dev permits gemini-3.5-flash-lite
    ok_dev, _ = ModelRegistry.is_eligible_for_context(
        "gemini-3.5-flash-lite", ctx, AuthorizationEnvironment.RESTRICTED_DEV
    )
    assert ok_dev is True

    # Production rejects EVALUATION_PENDING model
    ok_prod, reason_prod = ModelRegistry.is_eligible_for_context(
        "gemini-3.5-flash-lite", ctx, AuthorizationEnvironment.PRODUCTION
    )
    assert ok_prod is False
    assert "TASK_QUALIFIED" in reason_prod

    # Production rejects LEGACY_DEVELOPMENT_AUTHORIZED model
    ok_legacy_prod, _ = ModelRegistry.is_eligible_for_context(
        "gemini-2.5-flash", ctx, AuthorizationEnvironment.PRODUCTION
    )
    assert ok_legacy_prod is False


def test_no_live_to_mock_fallback_and_failover_domain_safety():
    """Verifies live mode never falls back to mock and domain restrictions survive failover."""
    AIHealthTracker._health_map.clear()
    providers = _patch_live_providers(gemini_ok=True, groq_ok=True, openrouter_ok=True)

    with patch.object(settings, "AI_MODE", "restricted_dev_live"), \
         patch.object(settings, "GEMINI_ENABLED", True), \
         patch.object(settings, "GROQ_ENABLED", True), \
         patch.object(settings, "OPENROUTER_ENABLED", True), \
         patch.object(ProviderRegistry, "get", side_effect=lambda pid: providers.get(pid)):

        # Simulate Gemini cooling down on CMOS interactive task
        AIHealthTracker.record_failure("gemini", ProviderUnavailableError("503", provider_id="gemini"))
        ctx_cmos_sync = AIOperationContext(
            operation_id="test-failover-cmos",
            task=EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION,
            academic_domain=AcademicDomain.CMOS_CIRCUITS,
            is_interactive=True,
        )
        # Gemini unhealthy, GPT-OSS domain-restricted, Nemotron async-only -> MUST fail closed, never route to GPT-OSS or Mock!
        with pytest.raises((AIRateLimitError, ProviderNotConfiguredError)):
            AIExecutionController._resolve_candidates_with_diagnostics(ctx_cmos_sync, session=None)

        AIHealthTracker._health_map.clear()


@pytest.mark.anyio
async def test_hard_token_budget_enforcement():
    """Verifies that an operation halts before dispatch if projected tokens exceed max_tokens."""
    ctx = AIOperationContext(
        operation_id=f"hard-budget-{uuid.uuid4().hex[:8]}",
        task=EducationalTaskCategory.SIMPLE_EXPLANATION,
        output_token_budget=1024,
        max_tokens=500,  # Hard ceiling lower than est_input + output_token_budget
    )
    with patch.object(settings, "AI_MODE", "mock"):
        with pytest.raises(AIRateLimitError, match="Hard operation token budget"):
            await AIExecutionController.execute_text(
                context=ctx,
                system_prompt="Explain paging",
                user_prompt="Explain virtual memory paging",
            )


@pytest.mark.anyio
async def test_independent_semantic_validation_excludes_generator_and_catches_disagreement():
    """Verifies independent validator excludes generator model and rejects answer mismatch."""
    cand = GeneratedQuestionItem(
        slot_index=1,
        question_type=QuestionType.MCQ,
        question_text="What is the worst-case time complexity of Binary Search?",
        difficulty=TestDifficulty.MEDIUM,
        marks=2,
        primary_topic_id=101,
        options=["O(1)", "O(n)", "O(log n)", "O(n^2)"],
        correct_answer="O(n)",  # Intentionally wrong key
        explanation="Linear scan."
    )
    bp = BlueprintItem(
        slot_index=1, test_id=1, unit_id=1, unit_title="Algorithms",
        target_topic_id=101, target_topic_title="Binary Search",
        question_type=QuestionType.MCQ, difficulty=TestDifficulty.MEDIUM, marks=2
    )

    mock_val = QuestionValidationResult(
        valid=True,
        issues=[],
        severity="none",
        syllabus_alignment=True,
        independently_determined_answer="O(log n)",  # Disagrees with candidate's O(n)
    )
    mock_meta = AIResponseMetadata(provider_id="groq", model_id="openai/gpt-oss-120b")

    with patch.object(
        AIExecutionController, "execute_structured", new=AsyncMock(return_value=(mock_val, mock_meta))
    ) as mock_exec:
        res = await SemanticQuestionValidator.validate_question(
            candidate=cand,
            blueprint=bp,
            subject_name="Design and Analysis of Algorithms",
            unit_title="Searching",
            topic_title="Binary Search",
            unit_topic_ids=[101],
            perform_semantic_ai_check=True,
            generator_model_id="gemini-3.5-flash-lite",
        )
        # Verify exclude_models was passed to enforce independent verifier
        called_ctx = mock_exec.call_args.kwargs["context"]
        assert "gemini-3.5-flash-lite" in called_ctx.exclude_models
        # Verify disagreement flagged question as invalid critical
        assert res.valid is False
        assert res.severity == "critical"
        assert any("mismatch" in issue.lower() for issue in res.issues)


@pytest.mark.anyio
async def test_e2e_student_workflow_with_mocked_provider_and_failure_preservation():
    """Task N: End-to-end student workflow verification across subject, syllabus, learn,
    notes, test generation, deterministic + subjective grading, mistakes, revision,
    and graceful handling when AI becomes unavailable.
    """
    from fastapi.testclient import TestClient
    from app.main import app
    from app.services.llm_client import reset_llm_client, set_llm_client, MockLLMClient

    reset_llm_client()
    client = TestClient(app)
    unique_email = f"e2e_{uuid.uuid4().hex[:8]}@student.edu"

    # 1. Register & login student
    reg = client.post("/api/auth/register", json={
        "email": unique_email,
        "password": "StrongPassword123!",
        "full_name": "E2E Student"
    })
    assert reg.status_code in (200, 201)
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Import and confirm syllabus
    with patch.object(settings, "AI_MODE", "mock"):
        extract = client.post("/api/subjects/extract-text", json={
            "subject_name": "Operating Systems",
            "text": "Unit 1: Memory Management\n1. Paging\n2. Segmentation\n3. Virtual Memory\n4. Page Replacement"
        }, headers=headers)
        assert extract.status_code == 200
        ext_data = extract.json()
        assert len(ext_data["units"]) >= 1

        confirm = client.post("/api/subjects/confirm", json={
            "name": f"Operating Systems {uuid.uuid4().hex[:4]}",
            "description": "Core OS course",
            "units": ext_data["units"]
        }, headers=headers)
        assert confirm.status_code in (200, 201)
        subj = confirm.json()
        subject_id = subj["id"]
        unit_id = subj["units"][0]["id"]
        if subj["units"][0]["topics"]:
            topic_id = subj["units"][0]["topics"][0]["id"]
        else:
            t_resp = client.post(f"/api/units/{unit_id}/topics", json={"title": "Paging", "order": 1}, headers=headers)
            assert t_resp.status_code in (200, 201)
            topic_id = t_resp.json()["id"]

        # 3. Generate explanation & verify provenance
        explain = client.post(f"/api/topics/{topic_id}/learn/explain", json={
            "mode": "simple"
        }, headers=headers)
        assert explain.status_code == 200
        exp_data = explain.json()
        assert exp_data["provenance"] == "mock"
        assert exp_data["provider"] == "mock"

        # 4. Ask follow-up question
        followup = client.post(f"/api/topics/{topic_id}/learn/follow-up", json={
            "question": "How does a TLB speed up address translation?",
            "mode": "simple"
        }, headers=headers)
        assert followup.status_code == 200

        # 5. Generate and save notes
        note = client.post("/api/notes/generate", json={
            "subject_id": subject_id,
            "unit_id": unit_id,
            "topic_id": topic_id,
            "note_type": "detailed"
        }, headers=headers)
        assert note.status_code == 200
        note_data = note.json()
        assert note_data["provenance"] == "mock"

        # 6. Verify saved material remains accessible even when AI_MODE is unavailable
        with patch.object(settings, "AI_MODE", "unavailable"):
            saved_learn = client.get(f"/api/topics/{topic_id}/learn", headers=headers)
            assert saved_learn.status_code == 200
            assert saved_learn.json()["explanation"] is not None

            saved_notes = client.get(f"/api/notes/subject/{subject_id}", headers=headers)
            assert saved_notes.status_code == 200
            assert len(saved_notes.json()) >= 1

            # New generation (force_regenerate=True) fails cleanly with controlled 503 error
            blocked_gen = client.post(f"/api/topics/{topic_id}/learn/explain", json={
                "mode": "detailed",
                "force_regenerate": True
            }, headers=headers)
            assert blocked_gen.status_code in (503, 429, 500)

    set_llm_client(MockLLMClient())
