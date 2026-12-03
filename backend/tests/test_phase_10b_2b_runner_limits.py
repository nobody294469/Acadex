import asyncio
from unittest.mock import AsyncMock, patch
from sqlmodel import Session, select

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall, AIQuotaReservation
from app.services.ai.errors import ProviderUnavailableError
from app.services.ai.health_tracker import AIHealthTracker
from app.schemas.syllabus import TopicExtraction, UnitExtraction, SyllabusExtractionResult
from app.services.syllabus_service import normalize_extraction_subtopics
from scripts.run_phase_10b_2b_syllabus_eval import (
    MAX_INPUT_TOKENS,
    MAX_OUTPUT_TOKENS,
    CUMULATIVE_TOKEN_BUDGET,
    run_bounded_syllabus_eval,
)


def test_phase_10b_2b_runner_mock_limits_and_mode_restoration(session: Session):
    sample = (
        "Course: Design and Analysis of Algorithms\n"
        "Unit 1: Asymptotic Analysis\n"
        "- Master Theorem\n"
        "- Big-O Notation\n"
    )
    res = asyncio.run(
        run_bounded_syllabus_eval(
            raw_text=sample,
            subject_name="Design and Analysis of Algorithms",
            live=False,
            session=session,
        )
    )
    assert res["status"] == "completed"
    assert res["provider"] == "mock"
    assert res["max_requests"] == 1
    assert res["max_retries"] == 0
    assert res["max_output_tokens"] == MAX_OUTPUT_TOKENS
    assert res["cumulative_token_budget"] == CUMULATIVE_TOKEN_BUDGET
    assert settings.AI_MODE == "mock"
    assert settings.AI_FREE_ONLY is True


def test_phase_10b_2b_runner_rejects_oversized_input_without_calling_ai(session: Session):
    oversized = "Unit 1: Topics\n" + ("- Asymptotic recurrence analysis topic\n" * 400)
    try:
        asyncio.run(run_bounded_syllabus_eval(raw_text=oversized, live=False, session=session))
        assert False, "Expected AIRateLimitError for oversized input"
    except Exception as exc:
        assert str(MAX_INPUT_TOKENS) in str(exc) or "exceed" in str(exc).lower()
    assert settings.AI_MODE == "mock"


def test_phase_10b_2b_runner_restores_mock_mode_on_failure_and_no_retry(session: Session):
    sample = "Unit 1: Asymptotic Analysis\n- Master Theorem\n"
    try:
        with patch(
            "app.services.ai.providers.gemini_provider.GeminiProvider.generate_structured",
            new=AsyncMock(side_effect=ProviderUnavailableError("Simulated 503", provider_id="gemini", model_id="gemini-3.5-flash-lite")),
        ) as mocked_gen:
            res = asyncio.run(
                run_bounded_syllabus_eval(
                    raw_text=sample,
                    subject_name="Design and Analysis of Algorithms",
                    live=True,
                    session=session,
                )
            )
        assert res["status"] == "failed"
        assert mocked_gen.await_count <= 1
        assert settings.AI_MODE == "mock"
        assert settings.AI_AUTHORIZATION_TIER == "mock"
        assert settings.AI_FREE_ONLY is True

        op = session.exec(select(AIOperation).order_by(AIOperation.id.desc())).first()
        call = session.exec(select(AIProviderCall).order_by(AIProviderCall.id.desc())).first()
        qres = session.exec(select(AIQuotaReservation).order_by(AIQuotaReservation.id.desc())).first()
        assert op is not None and op.unknown_tokens_count == 1
        assert op.total_latency_ms > 0.0
        assert call is not None and call.latency_ms > 0.0
        assert qres is not None and qres.status == "uncertain_consumed"
    finally:
        AIHealthTracker.record_success("gemini")


def test_task_a_normalize_subtopics_preserves_algorithms_and_context():
    res = SyllabusExtractionResult(
        subject_name="Design and Analysis of Algorithms",
        units=[
            UnitExtraction(
                title="Unit -III : GREEDY Technique",
                order=3,
                topics=[
                    TopicExtraction(title="Minimum spanning tree", order=1, subtopics=["Prim's algorithm", "Kruskal's algorithm"]),
                    TopicExtraction(title="Knapsack problem", order=2),
                ],
            ),
            UnitExtraction(
                title="Unit IV: Dynamic Programming",
                order=4,
                topics=[
                    TopicExtraction(
                        title="General Strategy and Principle of optimality",
                        order=1,
                        subtopics=["Binomial Coefficient", "Coin changing problem", "0/1 Knapsack Problem", "Floyd's algorithm"],
                    )
                ],
            ),
        ],
    )
    norm = normalize_extraction_subtopics(res)
    u3_titles = [t.title for t in norm.units[0].topics]
    u4_titles = [t.title for t in norm.units[1].topics]
    assert "Prim's algorithm" in u3_titles and "Kruskal's algorithm" in u3_titles
    assert "Knapsack problem" in u3_titles
    assert "0/1 Knapsack Problem" in u4_titles and "Floyd's algorithm" in u4_titles
    assert "Binomial Coefficient" in u4_titles and "Coin changing problem" in u4_titles
