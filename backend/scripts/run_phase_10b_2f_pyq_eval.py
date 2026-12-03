"""Phase 10B.2F Authorized Bounded PYQ & Unified Examination Resource Live Runner.

Executes strictly 4 Gemini gemini-3.5-flash-lite requests:
  1. PYQ_EXTRACTION: Source A (E&TC MM1001A, 27 Nov 2026) Q3 + Q4 excerpt.
  2. PYQ_EXTRACTION: Source B (Comp CS 3205, 26 Nov 2025) cross-branch excerpt.
  3. PYQ_ANSWER_GENERATION: Source A Q4(B) DP 0/1 Knapsack (max_tokens=1800).
  4. PYQ_ANSWER_GENERATION: Source A Q3(B) Prim vs Kruskal (max_tokens=1800).
Then runs deterministic analytics, preparation priorities, and source-based practice test creation (0 AI calls).
Always restores AI_MODE=mock, GROQ_ENABLED=False, OPENROUTER_ENABLED=False.
"""

from __future__ import annotations

import asyncio
import hashlib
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
from app.models.pyq import PYQPaper, PYQQuestion
from app.schemas.pyq import PYQAnswerRequest, PYQPaperCreateText, PYQPracticeGenerateRequest
from app.services.llm_client import reset_llm_client
from app.services.pyq_analytics_service import PYQAnalyticsService
from app.services.pyq_service import PYQService

ENTC_EXCERPT = (
    "[Page 1]\n"
    "Q. 3. Solve any two questions out of three questions, 5 marks each [Max marks: 10]\n"
    "A. Given an undirected graph with vertices V = {1,2,3,4,5,6} and weighted edges represented by the symmetric adjacency matrix W:\n"
    "W = [\n"
    "  [0, 2, 4, inf, inf, inf],\n"
    "  [2, 0, 1, 7, inf, inf],\n"
    "  [4, 1, 0, 3, 5, inf],\n"
    "  [inf, 7, 3, 0, 2, 6],\n"
    "  [inf, inf, 5, 2, 0, 3],\n"
    "  [inf, inf, inf, 6, 3, 0]\n"
    "]\n"
    "1. Apply Prim's algorithm starting from Vertex 1 to find a Minimum Spanning Tree.\n"
    "2. Trace the fringe edges examined at each step and indicate the tie-breaking choices if any occur.\n"
    "3. Calculate the total cost of the resulting MST. [5 marks]\n"
    "B. Differentiate between Prims algorithm and Kruskal's algorithm. [5 marks]\n"
    "C. A knapsack has a maximum capacity of 50 kg. There are 3 items with the following weights and profits:\n"
    "[Page 2]\n"
    "Item | Weight (kg) | Profit\n"
    "1 | 10 | 60\n"
    "2 | 20 | 100\n"
    "3 | 30 | 120\n"
    "Find the maximum profit using the greedy approach. [5 marks]\n"
    "Q. 4. Solve following, two compulsory questions, 5 marks each [Max marks: 10]\n"
    "A. Analyse the subproblem dependency matrix for the Coin Changing problem using coin denominations {1,3,4} for an amount of 6. "
    "Explain why a greedy approach fails here while Dynamic Programming guarantees optimality. [5 marks]\n"
    "B. A vegetable seller has to fetch the vegetables to the market in a sack with maximum capacity of 8 Kg. "
    "There are following items with their weights and profits:\n"
    "Items: 1, 2, 3, 4 | Weights Kg: 1, 3, 5, 7 | Profit Rs: 2, 4, 7, 10\n"
    "You are required to help the seller to select the items which will fetch him maximum profit. Hence, use dynamic programming method. [5 marks]"
)

COMP_EXCERPT = (
    "[Page 1]\n"
    "Q. 1. (a) For the following two recurrences give best possible asymptotic upper bound on T(n) as a function of n. "
    "Express your answer using Big Oh asymptotic notation.\n"
    "1. T(n) = T(sqrt(n)) + 1 where sqrt(n) denotes square root of n.\n"
    "2. T(n) = 3 T(n/2) + n. [4 marks]\n"
    "Q. 2. (a) Discuss the backtracking strategy? Elaborate it in detail through an example of n-queen problem. [5 marks]\n"
    "Q. 2. (b) Attempt Any ONE of the following. [5 marks]\n"
    "(i) 1. Give prover-verifier based definition of complexity class NP.\n"
    "2. Define NP-completeness and NP-hardness.\n"
    "Give two concrete examples of NP-complete problems. For each problem specify the input, the YES instances and the NO instance of the problem.\n"
    "Q. 3. (a) Consider a text over alphabet {a,b,c,d,e,f,g} relative frequencies of the characters are 5, 7, 8, 16, 18, 22, 24 respectively. "
    "Construct Huffman tree. Find Huffman encoding for each of the seven characters. Suppose original text contains total 1,00,000 characters what will be size of the text in bits after encoding. "
    "(4 marks for Huffman tree and correct codes, 1 mark for correct text size after encoding) [5 marks]"
)

EXPECTED_ENTC_SHA = "89b19509c96e4d35366900f7cb336e6038c80dc0dc15eef9244b1f2a677248ed"
EXPECTED_COMP_SHA = "ab12ac08c85cf32a9a169d71fd72d34ea864008cfba7d50d33a0c97e33b29d2c"


async def run_live_2f() -> Dict[str, Any]:
    if os.environ.get("PHASE_10B_2F_AUTHORIZED") != "1":
        raise RuntimeError("Requires PHASE_10B_2F_AUTHORIZED=1.")
    if os.environ.get("AI_MODE") != "restricted_dev_live":
        raise RuntimeError("Requires AI_MODE=restricted_dev_live.")
    if os.environ.get("AI_AUTHORIZATION_TIER") != "restricted_dev":
        raise RuntimeError("Requires AI_AUTHORIZATION_TIER=restricted_dev.")
    if os.environ.get("AI_FREE_ONLY", "").lower() != "true":
        raise RuntimeError("Requires AI_FREE_ONLY=true.")

    actual_entc_sha = hashlib.sha256(ENTC_EXCERPT.encode("utf-8")).hexdigest()
    actual_comp_sha = hashlib.sha256(COMP_EXCERPT.encode("utf-8")).hexdigest()
    assert actual_entc_sha == EXPECTED_ENTC_SHA, f"ENTC excerpt hash mismatch: {actual_entc_sha}"
    assert actual_comp_sha == EXPECTED_COMP_SHA, f"COMP excerpt hash mismatch: {actual_comp_sha}"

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

    engine = create_engine(f"sqlite:///{(BACKEND_DIR / 'study.db').as_posix()}", connect_args={"check_same_thread": False})
    started_at = datetime.now(timezone.utc)

    try:
        with Session(engine) as s:
            max_op_id_before = s.exec(select(AIOperation.id).order_by(AIOperation.id.desc())).first() or 0

            # Request 1: Source A (E&TC MM1001A Q3+Q4)
            req1 = PYQPaperCreateText(
                subject_id=156,
                title="VIT Pune E&TC ESE Nov 2026 (MM1001A) — Q3 & Q4 Excerpt",
                resource_type="previous_year_paper",
                source_description="Complete Q3 (any 2 of 3) and Q4 (both compulsory) excerpt from genuine 2-page E&TC ESE paper (MM1001A, 60 marks total; excerpt 25 available / 20 attempted marks). Locally transcribed from original photographs.",
                exam_year=2026,
                exam_session="Nov 2026 ESE",
                institution="Vishwakarma Institute of Technology, Pune",
                course_branch="E and TC",
                subject_code="MM1001A",
                exam_type="ESE",
                duration_mins=120,
                raw_text=ENTC_EXCERPT,
            )
            paper_a = await PYQService.create_paper_from_text(s, 111, req1, use_ai=True, force_ai=True)
            paper_a_confirmed = PYQService.confirm_paper(s, paper_a.id, 111)

            # Request 2: Source B (Computer CS 3205 cross-branch)
            req2 = PYQPaperCreateText(
                subject_id=156,
                title="VIT Pune Computer ESE Nov 2025 (CS 3205) — Cross-Branch Excerpt",
                resource_type="other_practice",
                source_description="Cross-branch Computer Engineering ESE PYQ (CS 3205, 26 Nov 2025, 2 of 3 pages available; Page 3 missing). Excluded from E&TC historical recurrence analytics. Privacy-sanitized local transcription.",
                exam_year=2025,
                exam_session="Nov 2025 ESE",
                institution="Vishwakarma Institute of Technology, Pune",
                course_branch="Computer",
                subject_code="CS 3205",
                exam_type="ESE",
                duration_mins=120,
                raw_text=COMP_EXCERPT,
            )
            paper_b = await PYQService.create_paper_from_text(s, 111, req2, use_ai=True, force_ai=True)
            paper_b_confirmed = PYQService.confirm_paper(s, paper_b.id, 111)

            # Locate Q4(B) and Q3(B) in Paper A
            q4b = next((q for q in paper_a_confirmed.questions if "4" in q.question_number and "b" in q.question_number.lower()), None)
            q3b = next((q for q in paper_a_confirmed.questions if "3" in q.question_number and "b" in q.question_number.lower()), None)
            assert q4b is not None, f"Could not locate Q4(B) in {[q.question_number for q in paper_a_confirmed.questions]}"
            assert q3b is not None, f"Could not locate Q3(B) in {[q.question_number for q in paper_a_confirmed.questions]}"

            # Request 3: Suggested answer for Q4(B) DP Knapsack (max_tokens=1800)
            ans_q4b = await PYQService.generate_suggested_answer(
                s, q4b.id, 111, PYQAnswerRequest(answer_style="exam_ready"), max_tokens=1800
            )

            # Request 4: Suggested answer for Q3(B) Prim vs Kruskal (max_tokens=1800)
            ans_q3b = await PYQService.generate_suggested_answer(
                s, q3b.id, 111, PYQAnswerRequest(answer_style="exam_ready"), max_tokens=1800
            )

            # Deterministic analytics & practice test (0 AI calls)
            analytics = PYQAnalyticsService.get_subject_analytics(s, 156, 111)
            priorities = PYQAnalyticsService.get_preparation_priorities(s, 156, 111)

            usable_ids = [q.id for q in paper_a_confirmed.questions if not q.has_diagram_dependency][:2]
            practice_test = PYQService.create_pyq_practice_test(
                s,
                111,
                PYQPracticeGenerateRequest(
                    subject_id=156,
                    title="Phase 10B.2F Source-Anchored DAA Practice",
                    question_ids=usable_ids,
                    duration_mins=15,
                ),
            )

            new_ops = s.exec(
                select(AIOperation).where(AIOperation.id > max_op_id_before).order_by(AIOperation.id)
            ).all()
            ai_calls = []
            for op in new_ops:
                for c in s.exec(select(AIProviderCall).where(AIProviderCall.operation_id == op.operation_id)).all():
                    ai_calls.append({
                        "operation_id": op.operation_id,
                        "task_category": op.task_category,
                        "provider_id": c.provider_id,
                        "requested_model": c.requested_model,
                        "actual_model": c.actual_model,
                        "status": c.status,
                        "input_tokens": c.input_tokens,
                        "output_tokens": c.output_tokens,
                        "total_tokens": c.total_tokens,
                        "latency_ms": c.latency_ms,
                        "final_outcome": json.loads(op.final_outcome) if op.final_outcome else None,
                    })

            total_tokens = sum(c["total_tokens"] or 0 for c in ai_calls)
            assert len(ai_calls) <= 4, f"Exceeded 4 calls: {len(ai_calls)}"
            assert total_tokens <= 12000, f"Exceeded 12000 tokens: {total_tokens}"

            return {
                "timestamp": started_at.isoformat(),
                "calls_made": len(ai_calls),
                "total_tokens": total_tokens,
                "max_tokens_authorized": 12000,
                "paper_a": paper_a_confirmed.model_dump(mode="json"),
                "paper_b": paper_b_confirmed.model_dump(mode="json"),
                "suggested_answer_q4b": ans_q4b.model_dump(mode="json"),
                "suggested_answer_q3b": ans_q3b.model_dump(mode="json"),
                "analytics": analytics.model_dump(mode="json"),
                "priorities": priorities.model_dump(mode="json"),
                "practice_test": practice_test,
                "ai_calls": ai_calls,
            }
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


def main() -> None:
    res = asyncio.run(run_live_2f())
    out_dir = REPO_ROOT / "docs" / "phase10b_2f_live_samples"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "stage_2f_live_result.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps({
        "calls_made": res["calls_made"],
        "total_tokens": res["total_tokens"],
        "paper_a_id": res["paper_a"]["id"],
        "paper_a_q_count": len(res["paper_a"]["questions"]),
        "paper_b_id": res["paper_b"]["id"],
        "paper_b_q_count": len(res["paper_b"]["questions"]),
        "practice_test": res["practice_test"],
    }, indent=2))


if __name__ == "__main__":
    main()
