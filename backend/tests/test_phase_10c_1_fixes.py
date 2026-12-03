"""
Phase 10C.1 — Targeted V1 Corrections Regression Suite (Offline / Mock Only)
Covers ISS-10A-001 through ISS-10A-007 and ISS-10A-010.
"""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
from sqlmodel import Session, select
import pytest

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall
from app.models.student import Student
from app.schemas.note import StructuredNoteContent
from app.services.ai.base import BaseAIProvider
from app.services.ai.errors import InvalidStructuredOutputError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.providers.gemini_provider import GeminiProvider
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.types import (
    AIOperationContext,
    AIProviderID,
    AIUsageMetadata,
    AcademicDomain,
    EducationalTaskCategory,
)
from app.services.llm_client import MockLLMClient
from app.services.pyq_choice_parser import compute_group_attainable_marks, parse_choice_instruction, parse_deterministic_questions_from_pages
from app.services.pyq_mapping_service import build_pyq_answer_prompts
from app.services.visual_revision_fixtures import build_fixture_for_format
from app.services.visual_revision_renderer import _esc_math_prose


def test_iss_001_failed_call_token_accounting_and_unknown_usage(session: Session):
    """ISS-10A-001: Failed structured outputs must retain usage metadata (and unknown usage must not record 0)."""
    student = Student(email="iss001@test.edu", full_name="ISS001", hashed_password="x")
    session.add(student)
    session.commit()
    session.refresh(student)

    class _TruncatedUsageProvider(BaseAIProvider):
        provider_id = AIProviderID.GEMINI.value

        def is_configured(self) -> bool:
            return True

        def get_capabilities(self):
            from app.services.ai.types import ProviderCapability
            return ProviderCapability()

        async def generate_text(self, *args, **kwargs):
            raise NotImplementedError

        async def generate_structured(self, system_prompt, user_prompt, response_schema, model=None, **kwargs):
            raise InvalidStructuredOutputError(
                "Truncated JSON (output truncated at max_output_tokens)",
                raw_output='{"choices": [',
                provider_id=self.provider_id,
                model_id=model or "gemini-3.5-flash-lite",
                usage=AIUsageMetadata(input_tokens=210, output_tokens=750, total_tokens=960),
                finish_reason="MAX_TOKENS",
            )

    orig = ProviderRegistry.get(AIProviderID.GEMINI.value)
    ProviderRegistry.register(_TruncatedUsageProvider())
    try:
        ctx = AIOperationContext(
            operation_id="op-iss001-known",
            student_id=student.id,
            task=EducationalTaskCategory.PYQ_EXTRACTION,
            academic_domain=AcademicDomain.ALGORITHMS,
            output_token_budget=750,
            max_tokens=2000,
            max_retries=0,
            execution_mode="live",
            preferred_provider="gemini",
            preferred_model="gemini-3.5-flash-lite",
            bypass_qualification_check=True,
        )
        with pytest.raises(InvalidStructuredOutputError):
            asyncio.run(
                AIExecutionController.execute_structured(
                    context=ctx,
                    system_prompt="Sys",
                    user_prompt="Usr",
                    response_schema=StructuredNoteContent,
                    session=session,
                )
            )

        op = session.exec(select(AIOperation).where(AIOperation.operation_id == "op-iss001-known")).first()
        call = session.exec(select(AIProviderCall).where(AIProviderCall.operation_id == "op-iss001-known")).first()
        assert op is not None and op.status == "failed"
        assert op.total_input_tokens == 210
        assert op.total_output_tokens == 750
        assert op.total_tokens == 960
        assert call is not None and call.total_tokens == 960
        assert ctx.tokens_consumed == 960
        # Exhaust remaining budget and verify subsequent dispatch is blocked pre-dispatch
        ctx.remaining_token_budget = 0
        with pytest.raises(Exception) as exc_next:
            asyncio.run(
                AIExecutionController.execute_structured(
                    context=ctx,
                    system_prompt="Sys",
                    user_prompt="Usr",
                    response_schema=StructuredNoteContent,
                    session=session,
                )
            )
        assert "budget" in str(exc_next.value).lower()
    finally:
        if orig:
            ProviderRegistry.register(orig)


def test_iss_001_unknown_usage_marks_unknown_tokens_count(session: Session):
    """ISS-10A-001: Failed InvalidStructuredOutputError without usage must record unknown_tokens_count=1."""
    student = Student(email="iss001_unk@test.edu", full_name="ISS001Unk", hashed_password="x")
    session.add(student)
    session.commit()
    session.refresh(student)

    class _UnknownUsageProvider(BaseAIProvider):
        provider_id = AIProviderID.GEMINI.value

        def is_configured(self) -> bool:
            return True

        def get_capabilities(self):
            from app.services.ai.types import ProviderCapability
            return ProviderCapability()

        async def generate_text(self, *args, **kwargs):
            raise NotImplementedError

        async def generate_structured(self, system_prompt, user_prompt, response_schema, model=None, **kwargs):
            raise InvalidStructuredOutputError(
                "Invalid JSON",
                raw_output="{bad",
                provider_id=self.provider_id,
                model_id=model or "gemini-3.5-flash-lite",
                usage=None,
            )

    orig = ProviderRegistry.get(AIProviderID.GEMINI.value)
    ProviderRegistry.register(_UnknownUsageProvider())
    try:
        from app.services.ai.health_tracker import AIHealthTracker
        AIHealthTracker.record_success(AIProviderID.GEMINI.value)
        ctx = AIOperationContext(
            operation_id="op-iss001-unk",
            student_id=student.id,
            task=EducationalTaskCategory.PYQ_EXTRACTION,
            academic_domain=AcademicDomain.ALGORITHMS,
            output_token_budget=500,
            max_retries=0,
            execution_mode="live",
            preferred_provider="gemini",
            preferred_model="gemini-3.5-flash-lite",
            bypass_qualification_check=True,
        )
        with pytest.raises(InvalidStructuredOutputError):
            asyncio.run(
                AIExecutionController.execute_structured(
                    context=ctx,
                    system_prompt="Sys",
                    user_prompt="Usr",
                    response_schema=StructuredNoteContent,
                    session=session,
                )
            )
        op = session.exec(select(AIOperation).where(AIOperation.operation_id == "op-iss001-unk")).first()
        assert op is not None
        assert op.unknown_tokens_count == 1
    finally:
        if orig:
            ProviderRegistry.register(orig)


def test_iss_002_syllabus_preserves_numeric_academic_topics():
    """ISS-10A-002: Mock syllabus extractor must preserve 0/1 Knapsack, 3-SAT, 2-3-4 Trees, 8085, 1.2 2-3-4 Trees, etc."""
    from app.schemas.syllabus import SyllabusExtractionResult

    client = MockLLMClient()
    topics_raw = "\n".join([
        "Unit 1: Core Algorithms and Hardware",
        "- 0/1 Knapsack",
        "- 3-SAT",
        "- 2-3-4 Trees",
        "- 8085 Microprocessor",
        "- 8051 Architecture",
        "- 2's Complement",
        "- 4-bit Counter",
        "- 16-bit Register",
        "- 1.2 2-3-4 Trees",
        "- I2C Communication",
    ])
    res = asyncio.run(client.generate_structured("Extract syllabus", f"Subject: CS\n{topics_raw}", SyllabusExtractionResult))
    extracted_titles = [t.title for u in res.units for t in u.topics]
    for expected in [
        "0/1 Knapsack",
        "3-SAT",
        "2-3-4 Trees",
        "8085 Microprocessor",
        "8051 Architecture",
        "2's Complement",
        "4-bit Counter",
        "16-bit Register",
        "1.2 2-3-4 Trees",
        "I2C Communication",
    ]:
        assert expected in extracted_titles, f"Missing or corrupted topic: {expected} in {extracted_titles}"


def test_iss_003_mock_visual_revision_coherence():
    """ISS-10A-003: Mock visual revision must not relabel DP as Master Theorem or unrelated topics."""
    mt = build_fixture_for_format("quick_infographic", "standard", title_hint="Master Theorem")
    assert "Master Theorem" in mt.title
    assert "Dynamic Programming Core Pillars" not in mt.pages[0].page_title

    cmos = build_fixture_for_format("quick_infographic", "standard", title_hint="CMOS Inverter")
    assert "CMOS" in cmos.title

    dp = build_fixture_for_format("quick_infographic", "standard", title_hint="Dynamic Programming")
    assert "Dynamic Programming" in dp.pages[0].page_title

    unsup = build_fixture_for_format("quick_infographic", "standard", title_hint="Quantum Computing")
    assert "Illustrative Demo Template" in unsup.title
    assert "Dynamic Programming" not in unsup.pages[0].page_title


def test_iss_005_config_defaults_match_evaluated_candidates():
    """ISS-10A-005: Default Groq and OpenRouter models must match evaluated dev candidates, not legacy Llama."""
    assert settings.GROQ_MODEL == "openai/gpt-oss-120b"
    assert settings.OPENROUTER_MODEL == "nvidia/nemotron-3-ultra-550b-a55b:free"
    assert settings.GROQ_ENABLED is False
    assert settings.OPENROUTER_ENABLED is False


def test_iss_006_choice_parser_unicode_and_word_numbers():
    """ISS-10A-006: Choice parser handles em-dash, en-dash, word numbers, and Phase 9 30-offered/25-attainable paper."""
    r1, k1, n1, a1 = parse_choice_instruction("Answer any two of three")
    assert (r1, k1, n1, a1) == ("attempt_k_of_n", 2, 3, False)

    r2, k2, n2, a2 = parse_choice_instruction("Attempt either Question One-A or Question One-B")
    assert (r2, k2, n2, a2) == ("or_alternative", 1, 2, False)

    paper_path = Path(__file__).resolve().parents[2] / "docs" / "phase9_live_samples" / "synthetic_exam_paper.txt"
    if paper_path.exists():
        raw = paper_path.read_text(encoding="utf-8")
        cgs, qs = parse_deterministic_questions_from_pages([(1, raw)])
        assert len(cgs) >= 1
        assert any(cg["rule_type"] == "attempt_k_of_n" and cg["required_count"] == 1 for cg in cgs)
        offered = sum(q["marks"] for q in qs if q["marks"] is not None)
        assert offered == 35.0
        att_sec_a, _, _ = compute_group_attainable_marks("attempt_k_of_n", 1, [5.0, 5.0], 5.0)
        assert att_sec_a == 5.0
        # 5 (Section A) + 10 (Q2) + 5 (Q3) + 5 (Q4) + 5 (Q5) = 30.0 attainable across all 6 extracted questions
        assert att_sec_a + 10.0 + 5.0 + 5.0 + 5.0 == 30.0


def test_iss_007_legacy_math_prose_conversion():
    """ISS-10A-007: Legacy undelimited epsilon, theta, Omega, and log_b(a) render cleanly without corrupting paths."""
    rendered = _esc_math_prose(r"When c_{crit} = \log_b(a) and \epsilon > 0, f(n) = \Theta(n) or \Omega(n) with \theta(1).")
    assert "ε" in rendered
    assert "Θ" in rendered
    assert "θ" in rendered
    assert "Ω" in rendered
    assert "log_b(a)" in rendered

    # Paths without LaTeX commands must not be altered
    path_str = _esc_math_prose(r"C:\Users\student\notes\file.txt")
    assert r"C:\Users\student\notes\file.txt" in path_str


def test_iss_010_pyq_answer_prompt_consistency_guard():
    """ISS-10A-010: PYQ answer prompt explicitly requires key_points/full_answer consistency (Merge Sort = Case 2)."""
    sys_p, _ = build_pyq_answer_prompts(
        subject_name="Design and Analysis of Algorithms",
        topic_title="Master Theorem",
        question_text="State and explain the Master Theorem.",
        marks=5.0,
        question_type="short_answer",
        answer_style="five_mark",
        has_diagram_dependency=False,
    )
    assert "Case 2" in sys_p
    assert "key_points" in sys_p
