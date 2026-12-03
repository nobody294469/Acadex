"""Phase 10B.2D Bounded Live Visual Revision Evaluation Runner.

Reuses the isolated DAA QA course (subject_id from Phase 10B.2C) and executes up to 3
sequential VISUAL_REVISION_GENERATION calls on gemini:gemini-3.5-flash-lite only:
1. Master Theorem Formula Sheet (uses recommend_format_for_scope first)
2. 0/1 Knapsack Worked Example (fixed n=3, W=5)
3. Prim's vs Kruskal's Comparison Sheet (fixed AB=1, AC=3, BC=2)

Exports actual PNG & PDF via VisualRevisionService.export_revision() (zero AI).
Always restores AI_MODE=mock and AI_FREE_ONLY=true in finally.
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import engine
from app.models.ai_usage import AIOperation, AIProviderCall
from app.schemas.visual_revision import VisualFormatRecommendRequest, VisualRevisionGenerateRequest
from app.services.ai.errors import sanitize_sensitive_data
from app.services.ai.health_tracker import AIHealthTracker
from app.services.llm_client import reset_llm_client
from app.services.visual_revision_service import VisualRevisionService
from scripts.run_phase_10b_2c_eval import setup_isolated_daa_course

MAX_CALLS = 3
MAX_CUMULATIVE_TOKENS = 7000
OUT_DIR = Path(r"d:\Study\docs\phase10b_2d_live_samples")

VISUAL_PLAN = [
    {
        "eval_id": 1,
        "name": "Master Theorem Formula Sheet",
        "max_output_tokens": 2500,
        "max_total_reservation": 4400,
        "expected_calls": 1,
    },
    {
        "eval_id": 2,
        "name": "0/1 Knapsack Worked Example",
        "max_output_tokens": 1500,
        "max_total_reservation": 3450,
        "expected_calls": 1,
    },
    {
        "eval_id": 3,
        "name": "Prim's vs Kruskal's Comparison Sheet",
        "max_output_tokens": 1500,
        "max_total_reservation": 3500,
        "expected_calls": 1,
    },
]


async def run_visual_evals(steps: List[int], live: bool = False) -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    orig = {
        "AI_MODE": settings.AI_MODE,
        "AI_AUTHORIZATION_TIER": settings.AI_AUTHORIZATION_TIER,
        "AI_FREE_ONLY": settings.AI_FREE_ONLY,
        "AI_MAX_RETRIES": settings.AI_MAX_RETRIES,
        "GEMINI_ENABLED": settings.GEMINI_ENABLED,
        "GEMINI_MODEL": settings.GEMINI_MODEL,
        "GROQ_ENABLED": settings.GROQ_ENABLED,
        "OPENROUTER_ENABLED": settings.OPENROUTER_ENABLED,
    }

    summary: Dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "live": live,
        "max_calls": MAX_CALLS,
        "max_cumulative_tokens": MAX_CUMULATIVE_TOKENS,
        "calls_used": 0,
        "tokens_used": 0,
        "results": {},
    }

    try:
        if live:
            settings.AI_MODE = "restricted_dev_live"
            settings.AI_AUTHORIZATION_TIER = "restricted_dev"
            settings.AI_FREE_ONLY = True
            settings.AI_MAX_RETRIES = 0
            settings.GEMINI_ENABLED = True
            settings.GEMINI_MODEL = "gemini-3.5-flash-lite"
            settings.GROQ_ENABLED = False
            settings.OPENROUTER_ENABLED = False
        else:
            settings.AI_MODE = "mock"
            settings.AI_AUTHORIZATION_TIER = "mock"
            settings.AI_FREE_ONLY = True
            settings.AI_MAX_RETRIES = 0
        reset_llm_client()

        with Session(engine) as session:
            env_data = setup_isolated_daa_course(session, suffix="live" if live else "mock")
            student = env_data["student"]
            subject = env_data["subject"]
            topics = env_data["topics"]
            summary["student_email"] = student.email
            summary["subject_id"] = subject.id

            for step in steps:
                plan = next(p for p in VISUAL_PLAN if p["eval_id"] == step)
                if summary["calls_used"] + plan["expected_calls"] > MAX_CALLS:
                    summary["results"][f"eval_{step}"] = {"status": "deferred_budget"}
                    continue
                if summary["tokens_used"] + plan["max_total_reservation"] > MAX_CUMULATIVE_TOKENS:
                    summary["results"][f"eval_{step}"] = {"status": "deferred_budget"}
                    continue
                if live and not AIHealthTracker.is_healthy("gemini"):
                    summary["results"][f"eval_{step}"] = {"status": "stopped_unhealthy"}
                    break

                before_ids = [o.id for o in session.exec(select(AIOperation).where(AIOperation.student_id == student.id)).all()]
                try:
                    rec_info = None
                    if step == 1:
                        t_mt = topics["1:Masters' theorem"]
                        rec = VisualRevisionService.recommend_format_for_scope(
                            session,
                            student.id,
                            VisualFormatRecommendRequest(
                                subject_id=subject.id,
                                scope_type="topic",
                                unit_id=t_mt.unit_id,
                                topic_ids=[t_mt.id],
                            ),
                        )
                        rec_info = rec.model_dump(mode="json")
                        req = VisualRevisionGenerateRequest(
                            subject_id=subject.id,
                            scope_type="topic",
                            unit_id=t_mt.unit_id,
                            topic_ids=[t_mt.id],
                            visual_format=rec.recommended_format,
                            theme="academic_infographic",
                            detail_level="standard",
                            custom_instruction="Create a concise, academically accurate, visually organized revision sheet suitable for engineering examination preparation. Include: Standard recurrence form, Critical exponent, Applicable assumptions, All three Master Theorem cases, Appropriate conditions and restrictions, Regularity condition, One small solved recurrence for each case, Important limitations. Prioritize readable mathematical content over decorative prose. Use compact structured output.",
                        )
                    elif step == 2:
                        t_ks = topics["4:0/1 Knapsack Problem"]
                        req = VisualRevisionGenerateRequest(
                            subject_id=subject.id,
                            scope_type="topic",
                            unit_id=t_ks.unit_id,
                            topic_ids=[t_ks.id],
                            visual_format="solved_example",
                            theme="academic_infographic",
                            detail_level="standard",
                            custom_instruction="Solve this fixed 0/1 Knapsack numerical problem: Item 1 (weight 2, value 3), Item 2 (weight 3, value 4), Item 3 (weight 4, value 5), capacity 5. Include the item table, DP recurrence, base cases, complete DP table, traceback, selected items (1 and 2, weight 5), and final optimal value (7).",
                        )
                    elif step == 3:
                        t_prim = topics["3:Prim's algorithm"]
                        t_krus = topics["3:Kruskal's algorithm"]
                        req = VisualRevisionGenerateRequest(
                            subject_id=subject.id,
                            scope_type="multi_topic",
                            unit_id=t_prim.unit_id,
                            topic_ids=[t_prim.id, t_krus.id],
                            visual_format="comparison_sheet",
                            theme="academic_infographic",
                            detail_level="standard",
                            custom_instruction="Create a visual comparison of Prim's and Kruskal's algorithms on the fixed connected undirected graph: AB = 1, AC = 3, BC = 2. Start Prim's from A. Show step-by-step edge selection, cycle avoidance, final MST (AB and BC, total weight = 3), and computational complexity. Do not invent extra edges.",
                        )
                    else:
                        raise ValueError(f"Unknown step {step}")

                    item = await VisualRevisionService.generate_visual_revision(
                        session=session,
                        student_id=student.id,
                        req=req,
                        max_tokens=plan["max_output_tokens"],
                        max_total_tokens=plan["max_total_reservation"],
                    )

                    # Export PNG & PDF (zero AI)
                    prefix = "live" if live else "mock"
                    png_bytes, _, _ = await VisualRevisionService.export_revision(session, item.id, student.id, "png")
                    pdf_bytes, _, _ = await VisualRevisionService.export_revision(session, item.id, student.id, "pdf")
                    png_path = OUT_DIR / f"{prefix}_vr_{step}.png"
                    pdf_path = OUT_DIR / f"{prefix}_vr_{step}.pdf"
                    png_path.write_bytes(png_bytes)
                    pdf_path.write_bytes(pdf_bytes)

                    new_ops = session.exec(
                        select(AIOperation).where(AIOperation.student_id == student.id, AIOperation.id.notin_(before_ids))
                    ).all()
                    ops_info = []
                    for o in new_ops:
                        calls = session.exec(select(AIProviderCall).where(AIProviderCall.operation_id == o.operation_id)).all()
                        ops_info.append(
                            {
                                "operation_id": o.operation_id,
                                "task_category": o.task_category,
                                "status": o.status,
                                "actual_calls_count": o.actual_calls_count,
                                "input_tokens": o.total_input_tokens,
                                "output_tokens": o.total_output_tokens,
                                "total_tokens": o.total_tokens,
                                "unknown_tokens_count": o.unknown_tokens_count,
                                "latency_ms": o.total_latency_ms,
                                "calls": [
                                    {
                                        "provider": c.provider_id,
                                        "requested_model": c.requested_model,
                                        "actual_model": c.actual_model,
                                        "status": c.status,
                                        "latency_ms": c.latency_ms,
                                    }
                                    for c in calls
                                ],
                            }
                        )
                    step_calls = sum(o["actual_calls_count"] for o in ops_info)
                    step_tokens = sum(o["total_tokens"] for o in ops_info)
                    summary["calls_used"] += step_calls
                    summary["tokens_used"] += step_tokens

                    payload = {
                        "status": "completed",
                        "plan": plan,
                        "recommendation": rec_info,
                        "revision_id": item.id,
                        "visual_format": item.visual_format,
                        "provenance": item.provenance,
                        "provider": item.provider,
                        "model": item.model,
                        "png_bytes": len(png_bytes),
                        "pdf_bytes": len(pdf_bytes),
                        "operations": ops_info,
                        "parsed_content": item.content.model_dump(mode="json"),
                    }
                    (OUT_DIR / f"{prefix}_vr_{step}.json").write_text(
                        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
                    )
                    summary["results"][f"eval_{step}"] = {
                        "status": "completed",
                        "revision_id": item.id,
                        "calls": step_calls,
                        "tokens": step_tokens,
                        "png_bytes": len(png_bytes),
                        "pdf_bytes": len(pdf_bytes),
                        "operations": ops_info,
                    }
                except Exception as exc:
                    summary["results"][f"eval_{step}"] = {
                        "status": "failed",
                        "error_type": type(exc).__name__,
                        "error": sanitize_sensitive_data(str(exc)),
                    }
                    break
        return summary
    finally:
        for k, v in orig.items():
            setattr(settings, k, v)
        reset_llm_client()


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 10B.2D Bounded Visual Revision Runner")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--steps", default="1,2,3")
    parser.add_argument("--out-dir", default="")
    args = parser.parse_args()
    if args.out_dir:
        global OUT_DIR
        OUT_DIR = Path(args.out_dir)
    steps = [int(s.strip()) for s in args.steps.split(",") if s.strip()]
    res = asyncio.run(run_visual_evals(steps=steps, live=args.live))
    prefix = "live" if args.live else "mock"
    (OUT_DIR / f"{prefix}_vr_summary.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Done ({prefix}): calls_used={res['calls_used']}/{MAX_CALLS}, tokens_used={res['tokens_used']}/{MAX_CUMULATIVE_TOKENS}")


if __name__ == "__main__":
    main()
