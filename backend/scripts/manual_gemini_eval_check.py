"""Manual verification script for Phase 5D subjective evaluation using real Gemini.

Usage:
    d:\\Study\\backend\\.venv\\Scripts\\python.exe backend/scripts/manual_gemini_eval_check.py

Tests:
1. Short Answer evaluation with partial credit.
2. Long Answer evaluation with rubric criterion breakdown.
"""

import asyncio
import json
import os
import sys

# Ensure backend root is on sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings
from app.services.llm_client import GeminiLLMClient
from app.schemas.evaluation import ShortAnswerEvaluationOutput, LongAnswerEvaluationOutput
from app.prompts.evaluate_answers import (
    SHORT_ANSWER_SYSTEM_PROMPT,
    LONG_ANSWER_SYSTEM_PROMPT,
    build_short_answer_eval_prompt,
    build_long_answer_eval_prompt,
)


async def main():
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        print("[!] No GEMINI_API_KEY found. Skipping live test.")
        return

    print(f"[*] Initializing Gemini client with model: {settings.GEMINI_MODEL}...")
    client = GeminiLLMClient(api_key=api_key, model_name=settings.GEMINI_MODEL)

    # 1. Short Answer Check
    print("\n" + "=" * 60)
    print("1. EVALUATING SHORT ANSWER (Embedded System Design)")
    print("=" * 60)
    sa_prompt = build_short_answer_eval_prompt(
        question_text="Explain the difference between write-through and write-back caching policies in embedded processors.",
        max_marks=4,
        reference_answer="In write-through caching, data is written simultaneously to both the cache and main memory, ensuring consistency at the expense of write latency. In write-back caching, data is written only to cache initially; main memory is updated only when the dirty cache line is evicted, reducing bus contention.",
        key_points=[
            "Write-through updates memory immediately on write",
            "Write-back updates memory only when cache line is evicted (dirty bit)",
            "Trade-off: consistency vs write latency/bus bandwidth"
        ],
        student_answer="Write through writes to both cache and memory right away, which makes it safe but slower. Write back only writes to cache first and uses a dirty flag so it doesn't slow down the processor as much.",
        subject_context="Embedded System Design"
    )

    sa_result = await client.generate_structured(
        system_prompt=SHORT_ANSWER_SYSTEM_PROMPT,
        user_prompt=sa_prompt,
        response_schema=ShortAnswerEvaluationOutput
    )

    print(f"Awarded Marks: {sa_result.awarded_marks} / 4.0")
    print(f"Correctness:   {sa_result.correctness}")
    print(f"Coverage:      {sa_result.coverage}")
    print(f"Feedback:      {sa_result.feedback}")
    print(f"Missing Pts:   {sa_result.missing_points}")
    print(f"Confidence:    {sa_result.confidence}")
    assert 0 <= sa_result.awarded_marks <= 4, "Bounds violation on Short Answer"

    # 2. Long Answer Check
    print("\n" + "=" * 60)
    print("2. EVALUATING LONG ANSWER WITH RUBRIC (Embedded System Design)")
    print("=" * 60)
    rubric = [
        {"criterion": "Explain watchdog timer architecture and reset mechanism", "marks": 2},
        {"criterion": "Describe windowed watchdog mode and early/late refresh detection", "marks": 2},
        {"criterion": "System recovery and fault-containment safety strategy", "marks": 2}
    ]
    la_prompt = build_long_answer_eval_prompt(
        question_text="Explain the architecture, configuration, and recovery mechanism of a Windowed Watchdog Timer (WWDG) in safety-critical microcontroller applications.",
        max_marks=6,
        reference_answer="A WWDG triggers a system reset if the counter underflows or if the software refreshes it too early (above the upper window limit). This detects both software lockups and erratic runaway loops.",
        rubric_criteria=rubric,
        student_answer="A watchdog timer resets the microcontroller when a counter counts down to zero without being serviced by the software kick. In a windowed watchdog, there is a lower and upper limit: if you service it too early or too late, it causes a reset. However, I didn't memorize the exact register settings.",
        subject_context="Embedded System Design"
    )

    la_result = await client.generate_structured(
        system_prompt=LONG_ANSWER_SYSTEM_PROMPT,
        user_prompt=la_prompt,
        response_schema=LongAnswerEvaluationOutput
    )

    print(f"Awarded Marks: {la_result.awarded_marks} / 6.0")
    print(f"Feedback:      {la_result.feedback}")
    print(f"Missing Pts:   {la_result.missing_points}")
    print("\nRubric Breakdown:")
    for idx, r in enumerate(la_result.rubric_results, 1):
        print(f"  [{idx}] {r.criterion}: satisfied={r.satisfied}, awarded=+{r.marks_awarded}")
        if r.evidence:
            print(f"      Evidence: \"{r.evidence}\"")

    assert 0 <= la_result.awarded_marks <= 6, "Bounds violation on Long Answer"
    print("\n" + "=" * 60)
    print("[OK] Live Gemini evaluation completed successfully!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
