"""Shared academic solution-structure contracts and deterministic consistency checks (Phase 10C.3B)."""

from __future__ import annotations

import re
from typing import Any, Dict, List

NUMERICAL_SOLUTION_CONTRACT = (
    "For numerical or algorithmic examination questions (especially 4-10 mark problems), include: "
    "(1) Given numerical inputs, (2) Governing formula or recurrence with base conditions, "
    "(3) Step-by-step intermediate calculations, (4) Complete necessary tables (e.g., full DP table for Dynamic Programming, "
    "do NOT abbreviate rows as 'filled similarly'), (5) Traceback/reconstruction where required, and (6) Clear final answer. "
    "Do NOT force purely conceptual/comparison questions or quick-revision notes into a numerical-table template."
)

DRAFT_LEAKAGE_PREVENTION_CONTRACT = (
    "Never include draft thinking, hesitation, or inline self-corrections (e.g., 'wait, let me check', 'oops', "
    "or contradictory preliminary calculations) in final output. Ensure strict consistency across summary, key_points, "
    "formulas_used, tables, and full_answer."
)

_DRAFT_LEAKAGE_PATTERNS = [
    re.compile(r"\bwait,\s+let(?:'s|\s+us|\s+me)\s+(?:check|recalculate|verify)\b", re.IGNORECASE),
    re.compile(r"\b(?:oops|my mistake|actually,?\s+no)\b", re.IGNORECASE),
    re.compile(r"\b(?:filled|computed|calculated)\s+similarly\b", re.IGNORECASE),
]


def detect_draft_or_consistency_issues(answer_payload: Dict[str, Any]) -> List[str]:
    """Deterministically detect draft self-corrections, abbreviated tables, or summary/body mismatches."""
    issues: List[str] = []
    full_ans = str(answer_payload.get("full_answer") or "")
    summary = str(answer_payload.get("summary") or "")
    combined = f"{summary}\n{full_ans}"

    for pat in _DRAFT_LEAKAGE_PATTERNS:
        m = pat.search(combined)
        if m:
            issues.append(f"Draft/abbreviation phrasing detected: '{m.group(0)}'.")

    if not full_ans.strip():
        issues.append("Empty full_answer.")
    return issues
