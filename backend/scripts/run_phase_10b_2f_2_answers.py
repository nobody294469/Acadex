"""Phase 10B.2F.2 Authorized Bounded Suggested-Answer Live Runner.

Executes strictly 2 Gemini gemini-3.5-flash-lite PYQ_ANSWER_GENERATION requests:
  1. paper_id=56, question_id=132 (Q4(B) DP 0/1 Knapsack, max_tokens=1800).
  2. paper_id=56, question_id=129 (Q3(B) Prim vs Kruskal, max_tokens=1800).
Then creates a source-based practice test from paper_id=56 (0 AI calls).
Always restores AI_MODE=mock, AI_FREE_ONLY=True, GROQ_ENABLED=False, OPENROUTER_ENABLED=False.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlmodel import Session, create_engine, select

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIProviderCall
from app.models.pyq import PYQQuestion
from app.schemas.pyq import PYQAnswerRequest, PYQPracticeGenerateRequest
from app.services.llm_client import reset_llm_client
from app.services.pyq_service import PYQService


async def run_live_2f2() -> Dict[str, Any]:
    if os.environ.get("PHASE_10B_2F_2_AUTHORIZED") != "1":
        raise RuntimeError("Requires PHASE_10B_2F_2_AUTHORIZED=1.")
    if os.environ.get("AI_MODE") != "restricted_dev_live":
        raise RuntimeError("Requires AI_MODE=restricted_dev_live.")
    if os.environ.get("AI_AUTHORIZATION_TIER") != "restricted_dev":
        raise RuntimeError("Requires AI_AUTHORIZATION_TIER=restricted_dev.")
    if os.environ.get("AI_FREE_ONLY", "").lower() != "true":
        raise RuntimeError("Requires AI_FREE_ONLY=true.")

    orig = (
        settings.AI_MODE,
        settings.AI_AUTHORIZATION_TIER,
        settings.AI_FREE_ONLY,
        settings.GEMINI_ENABLED,
        settings.GROQ_ENABLED,
        settings.OPENROUTER_ENABLED,
        settings.AI_MAX_RETRIES,
    )
    settings.AI_MODE = "restricted_dev_live"
    settings.AI_AUTHORIZATION_TIER = "restricted_dev"
    settings.AI_FREE_ONLY = True
    settings.GEMINI_ENABLED = True
    settings.GROQ_ENABLED = False
    settings.OPENROUTER_ENABLED = False
    settings.AI_MAX_RETRIES = 0
    reset_llm_client()

    out_dir = REPO_ROOT / "docs" / "phase10b_2f_2_live_samples"
    out_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{(BACKEND_DIR / 'study.db').as_posix()}")

    try:
        with Session(engine) as s:
            max_op_before = max((op.id or 0) for op in s.exec(select(AIOperation)).all())

            # Request 1: Q4(B) DP 0/1 Knapsack (question_id=132, max_tokens=1800)
            ans_132 = await PYQService.generate_suggested_answer(
                s,
                question_id=132,
                student_id=111,
                req=PYQAnswerRequest(answer_style="numerical", force_regenerate=True),
                max_tokens=1800,
            )
            (out_dir / "req1_q132_intermediate.json").write_text(
                ans_132.model_dump_json(indent=2), encoding="utf-8"
            )

            # Request 2: Q3(B) Prim vs Kruskal (question_id=129, max_tokens=1800)
            ans_129 = await PYQService.generate_suggested_answer(
                s,
                question_id=129,
                student_id=111,
                req=PYQAnswerRequest(answer_style="numerical", force_regenerate=True),
                max_tokens=1800,
            )

            # Create source-based practice test from paper_id=56 (0 AI calls)
            practice = PYQService.create_pyq_practice_test(
                s,
                subject_id=156,
                student_id=111,
                req=PYQPracticeGenerateRequest(
                    title="VIT Pune E&TC MM1001A — Recovered Q3 & Q4 Practice (10B.2F.2)",
                    paper_ids=[56],
                    practice_mode="source_only",
                    question_count=5,
                ),
            )

            new_ops = s.exec(
                select(AIOperation).where(AIOperation.id > max_op_before).order_by(AIOperation.id)
            ).all()
            new_op_ids = [op.operation_id for op in new_ops]
            new_calls = (
                s.exec(
                    select(AIProviderCall)
                    .where(AIProviderCall.operation_id.in_(new_op_ids))
                    .order_by(AIProviderCall.id)
                ).all()
                if new_op_ids
                else []
            )

            total_new_tokens = sum(op.total_tokens or 0 for op in new_ops)
            assert len(new_ops) == 2, f"Expected 2 new AI operations, got {len(new_ops)}"
            assert total_new_tokens <= 5000, f"Exceeded 5,000 token budget: {total_new_tokens}"

            result = {
                "stage": "10B.2F.2",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "requests_executed": len(new_ops),
                "total_additional_tokens": total_new_tokens,
                "cumulative_stage_tokens": 3112 + total_new_tokens,
                "ai_operations": [op.model_dump(mode="json") for op in new_ops],
                "ai_provider_calls": [c.model_dump(mode="json") for c in new_calls],
                "answer_q132": ans_132.model_dump(mode="json"),
                "answer_q129": ans_129.model_dump(mode="json"),
                "practice_test": practice,
            }
            (out_dir / "stage_2f2_live_result.json").write_text(
                json.dumps(result, indent=2), encoding="utf-8"
            )
            print(
                json.dumps(
                    {
                        "requests_executed": len(new_ops),
                        "total_additional_tokens": total_new_tokens,
                        "cumulative_stage_tokens": 3112 + total_new_tokens,
                        "practice_test": practice,
                    },
                    indent=2,
                )
            )
            return result
    finally:
        (
            settings.AI_MODE,
            settings.AI_AUTHORIZATION_TIER,
            settings.AI_FREE_ONLY,
            settings.GEMINI_ENABLED,
            settings.GROQ_ENABLED,
            settings.OPENROUTER_ENABLED,
            settings.AI_MAX_RETRIES,
        ) = orig
        reset_llm_client()


if __name__ == "__main__":
    asyncio.run(run_live_2f2())
