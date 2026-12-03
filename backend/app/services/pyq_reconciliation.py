"""Hierarchical PYQ question identity, deduplication, and extraction reconciliation."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from app.services.pyq_choice_parser import parse_choice_instruction
from app.services.pyq_ingestion import normalize_question_text

CANONICAL_RULE_TYPES = {
    "all_compulsory",
    "attempt_k_of_n",
    "or_alternative",
    "a_compulsory_b_or_c",
    "ambiguous",
}

_RULE_TYPE_ALIASES = {
    "select_n_from_m": "attempt_k_of_n",
    "any_k_of_n": "attempt_k_of_n",
    "choose_k_of_n": "attempt_k_of_n",
    "compulsory": "all_compulsory",
    "all": "all_compulsory",
    "or": "or_alternative",
    "either_or": "or_alternative",
}


def _tokenize_label(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    cleaned = re.sub(r"^\s*q\.?\s*(?=\d)", "", raw.strip(), flags=re.IGNORECASE)
    return [tok.lower() for tok in re.findall(r"[a-zA-Z0-9]+", cleaned)]


def canonical_question_identity(
    question_number: str,
    parent_question_number: Optional[str] = None,
    choice_group_label: Optional[str] = None,
) -> Tuple[str, ...]:
    """Build a canonical hierarchical identity tuple for a PYQ question.

    Distinguishes e.g. Q3(B) ('3','b') vs Q4(B) ('4','b'), Q2(b)(i) ('2','b','i')
    vs Q2(b)(ii) ('2','b','ii'), while remaining invariant across pages.
    """
    q_toks = _tokenize_label(question_number)
    p_toks = _tokenize_label(parent_question_number)

    if not p_toks and choice_group_label and q_toks and not q_toks[0].isdigit():
        p_toks = _tokenize_label(choice_group_label)

    if p_toks:
        if len(q_toks) >= len(p_toks) and q_toks[: len(p_toks)] == p_toks:
            combined = q_toks
        else:
            combined = p_toks + q_toks
    else:
        combined = q_toks

    return tuple(combined) if combined else (question_number.strip().lower(),)


def format_canonical_identity(identity: Tuple[str, ...]) -> str:
    return ".".join(identity)


def normalize_choice_rule_type(
    rule_type: Optional[str],
    instruction_text: Optional[str],
    required_count: Optional[int],
    offered_count: Optional[int],
) -> Tuple[str, Optional[int], Optional[int], bool]:
    """Normalize AI-emitted choice rule_type into canonical parser values."""
    raw = (rule_type or "").strip().lower()
    if raw in CANONICAL_RULE_TYPES:
        return raw, required_count, offered_count, (raw == "ambiguous")

    if raw in _RULE_TYPE_ALIASES:
        mapped = _RULE_TYPE_ALIASES[raw]
        return mapped, required_count, offered_count, False

    if raw == "any":
        if offered_count == 2 and required_count in (None, 1):
            return "or_alternative", 1, 2, False
        if required_count is not None:
            return "attempt_k_of_n", required_count, offered_count, False

    parsed_rule, parsed_req, parsed_off, is_ambig = parse_choice_instruction(instruction_text or "")
    return (
        parsed_rule,
        required_count if required_count is not None else parsed_req,
        offered_count if offered_count is not None else parsed_off,
        is_ambig,
    )


def deduplicate_and_merge_candidates(
    candidates: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[str], List[Dict[str, Any]]]:
    """Deduplicate extracted candidates by canonical hierarchical identity.

    - Exact duplicates or cross-page continuations are merged without creating duplicate rows.
    - Conflicting candidates sharing the same canonical identity are NEVER silently discarded;
      they are recorded in `conflicts` and surfaced in `diagnostics` for review.
    """
    merged: List[Dict[str, Any]] = []
    by_ident: Dict[Tuple[str, ...], int] = {}
    diagnostics: List[str] = []
    conflicts: List[Dict[str, Any]] = []

    for cand in candidates:
        orig_txt = (cand.get("original_text") or "").strip()
        if not orig_txt:
            continue
        ident = canonical_question_identity(
            cand.get("question_number") or "",
            cand.get("parent_question_number"),
            cand.get("choice_group_label"),
        )
        cand_norm = normalize_question_text(orig_txt)

        if ident not in by_ident:
            item = dict(cand)
            item["_canonical_id"] = format_canonical_identity(ident)
            by_ident[ident] = len(merged)
            merged.append(item)
            continue

        idx = by_ident[ident]
        existing = merged[idx]
        ex_norm = normalize_question_text(existing.get("original_text") or "")

        if cand_norm == ex_norm:
            if existing.get("marks") is None and cand.get("marks") is not None:
                existing["marks"] = cand["marks"]
            diagnostics.append(
                f"Merged exact duplicate candidate for canonical id '{format_canonical_identity(ident)}'."
            )
            continue

        # Cross-page continuation / overlap where one text contains the other
        if cand_norm in ex_norm or ex_norm in cand_norm:
            if len(orig_txt) > len((existing.get("original_text") or "").strip()):
                existing["original_text"] = orig_txt
            if existing.get("marks") is None and cand.get("marks") is not None:
                existing["marks"] = cand["marks"]
            diagnostics.append(
                f"Consolidated cross-page/overlapping candidate for canonical id '{format_canonical_identity(ident)}'."
            )
            continue

        # Conflicting wording for the same canonical identity: preserve diagnostic & flag conflict
        cid_str = format_canonical_identity(ident)
        conflicts.append(
            {
                "canonical_id": cid_str,
                "existing_question_number": existing.get("question_number"),
                "existing_text": existing.get("original_text"),
                "conflicting_question_number": cand.get("question_number"),
                "conflicting_text": orig_txt,
                "source_page": cand.get("source_page"),
            }
        )
        diagnostics.append(
            f"Unresolved duplicate identity conflict for '{cid_str}': kept first candidate and flagged for review."
        )

    return merged, diagnostics, conflicts


def reconcile_extracted_persistence(
    merged_candidates: List[Dict[str, Any]],
    persisted_questions: List[Any],
    choice_groups: List[Any],
    diagnostics: List[str],
    conflicts: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Verify candidate-to-DB persistence integrity, choice-group completeness, and marks."""
    expected_count = len(merged_candidates)
    persisted_count = len(persisted_questions)
    issues: List[str] = list(diagnostics)

    persisted_idents = [
        format_canonical_identity(
            canonical_question_identity(q.question_number, q.parent_question_number)
        )
        for q in persisted_questions
    ]

    if persisted_count != expected_count:
        issues.append(
            f"Reconciliation failure: {expected_count} unique candidates expected, but {persisted_count} persisted."
        )

    unknown_marks = [
        q.question_number for q in persisted_questions if getattr(q, "marks", None) is None
    ]
    if unknown_marks:
        issues.append(
            f"Questions missing explicit marks (review recommended): {', '.join(unknown_marks)}."
        )

    # Verify choice-group offered_count vs persisted questions
    q_count_by_gid: Dict[int, int] = {}
    for q in persisted_questions:
        gid = getattr(q, "choice_group_id", None)
        if gid is not None:
            q_count_by_gid[gid] = q_count_by_gid.get(gid, 0) + 1

    missing_alternatives: List[str] = []
    for cg in choice_groups:
        actual = q_count_by_gid.get(cg.id, 0)
        offered = getattr(cg, "offered_count", None)
        if offered is not None and actual < offered:
            msg = (
                f"Choice group '{cg.group_label}' declares {offered} offered option(s) "
                f"but only {actual} persisted."
            )
            missing_alternatives.append(msg)
            issues.append(msg)

    if persisted_count != expected_count:
        status = "reconciliation_failed"
    elif conflicts:
        status = "reconciliation_conflict"
    else:
        status = "complete"

    return {
        "status": status,
        "expected_count": expected_count,
        "persisted_count": persisted_count,
        "persisted_canonical_ids": persisted_idents,
        "unknown_marks_questions": unknown_marks,
        "missing_alternatives": missing_alternatives,
        "conflicts": conflicts,
        "issues": issues,
    }


def serialize_reconciliation_gaps(gaps: List[str], reconciliation: Dict[str, Any]) -> Optional[str]:
    combined = list(gaps) + [i for i in reconciliation.get("issues", []) if i not in gaps]
    if not combined:
        return None
    return json.dumps(combined)
