import asyncio
from unittest.mock import AsyncMock, patch
from sqlmodel import Session, select

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall
from app.models.visual_revision import VisualRevision
from app.schemas.visual_revision import VisualRevisionGenerateRequest
from app.services.ai.errors import InvalidStructuredOutputError
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.types import AIUsageMetadata
from app.services.llm_client import reset_llm_client
from app.services.visual_revision_service import VisualRevisionService, compute_visual_output_budget
from scripts.run_phase_10b_2c_eval import setup_isolated_daa_course


def test_format_aware_visual_output_budget_policy():
    quick_concise = compute_visual_output_budget("quick_infographic", "concise", 1)
    formula_std = compute_visual_output_budget("formula_sheet", "standard", 1)
    solved_det = compute_visual_output_budget("solved_example", "detailed", 1)
    multi_comp = compute_visual_output_budget("comparison_sheet", "standard", 3)

    assert 1400 <= quick_concise < formula_std < solved_det <= 6000
    assert multi_comp > compute_visual_output_budget("comparison_sheet", "standard", 1)


def test_visual_revision_max_tokens_rejected_not_saved_and_accounts_usage(session: Session):
    env_data = setup_isolated_daa_course(session, suffix="vr_budget_test")
    student = env_data["student"]
    subject = env_data["subject"]
    t_mt = env_data["topics"]["1:Masters' theorem"]

    orig = (settings.AI_MODE, settings.AI_AUTHORIZATION_TIER, settings.AI_FREE_ONLY, settings.AI_MAX_RETRIES)
    before_vr_count = len(session.exec(select(VisualRevision).where(VisualRevision.student_id == student.id)).all())

    try:
        settings.AI_MODE = "restricted_dev_live"
        settings.AI_AUTHORIZATION_TIER = "restricted_dev"
        settings.AI_FREE_ONLY = True
        settings.AI_MAX_RETRIES = 0
        reset_llm_client()

        trunc_err = InvalidStructuredOutputError(
            "Truncated JSON (output truncated at max_output_tokens)",
            raw_output='{"schema_version": "1.0", "title": "Truncated',
            provider_id="gemini",
            model_id="gemini-3.5-flash-lite",
            usage=AIUsageMetadata(input_tokens=1020, output_tokens=2490, total_tokens=3510),
            finish_reason="MAX_TOKENS",
        )

        with patch(
            "app.services.ai.providers.gemini_provider.GeminiProvider.generate_structured",
            new=AsyncMock(side_effect=trunc_err),
        ) as mocked_gen:
            try:
                asyncio.run(
                    VisualRevisionService.generate_visual_revision(
                        session=session,
                        student_id=student.id,
                        req=VisualRevisionGenerateRequest(
                            subject_id=subject.id,
                            scope_type="topic",
                            unit_id=t_mt.unit_id,
                            topic_ids=[t_mt.id],
                            visual_format="formula_sheet",
                            theme="academic_infographic",
                            detail_level="standard",
                        ),
                        max_tokens=2500,
                        max_total_tokens=4800,
                        max_retries=0,
                    )
                )
                assert False, "Expected InvalidStructuredOutputError on MAX_TOKENS"
            except InvalidStructuredOutputError:
                pass

        assert mocked_gen.await_count == 1
        after_vr_count = len(session.exec(select(VisualRevision).where(VisualRevision.student_id == student.id)).all())
        assert after_vr_count == before_vr_count  # Incomplete JSON NOT saved

        op = session.exec(
            select(AIOperation).where(AIOperation.student_id == student.id).order_by(AIOperation.id.desc())
        ).first()
        call = session.exec(select(AIProviderCall).order_by(AIProviderCall.id.desc())).first()
        assert op is not None and op.total_tokens == 3510 and op.unknown_tokens_count == 0
        assert call is not None and call.latency_ms > 0.0
    finally:
        settings.AI_MODE, settings.AI_AUTHORIZATION_TIER, settings.AI_FREE_ONLY, settings.AI_MAX_RETRIES = orig
        reset_llm_client()
        AIHealthTracker.record_success("gemini")
