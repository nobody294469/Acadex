"""Minimal Shared Read-Only Curated Knowledge Library & Deterministic Renderer.

Loads:
1. Feasibility pilot cards (`app/data/curated_knowledge_cards.json`, 10 cards)
2. Imported subject knowledge packs (`app/data/packs/*.json`), maintaining
   three separate representations per concept:
   - Comprehensive student-facing reference markdown (`master_reference_markdown`)
   - Compact AI grounding card (`compact_card` with claim-level verification tags)
   - Practice questions & marking rubrics (`question_bank`, explicitly non-PYQ)

Zero AI inference tokens or operation quota are consumed by any method here.
"""

import json
import pathlib
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from app.schemas.learn import (
    ExplanationExample,
    ExplanationSection,
    TopicExplanationResponse,
)
from app.schemas.note import (
    NoteDefinitionItem,
    NoteFormulaItem,
    NoteQAItem,
    NoteSection,
    StructuredNoteContent,
)
from app.schemas.visual_revision import (
    ExamTipBlock,
    FormulaBlock,
    NumericalTableBlock,
    TextBlock,
    VerifiedDiagramBlock,
    VisualBlock,
    VisualRevisionContent,
    VisualRevisionPage,
)
from app.services.compact_assembly import (
    _DETERMINISTIC_TRUTH_TABLES,
    _VERIFIED_PRIMITIVE_INFO,
)

_DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
_CARDS_FILE = _DATA_DIR / "curated_knowledge_cards.json"
_PACKS_DIR = _DATA_DIR / "packs"

_CONFLICTING_DOMAIN_GROUPS: List[Tuple[set[str], set[str]]] = [
    ({"cmos", "vlsi", "mosfet", "nand", "nor", "inverter", "digital"}, {"operating system", "database", "dbms", "networking", "laplace"}),
    ({"arm7", "lpc2148", "adc", "embedded", "microcontroller", "interrupt", "pll", "harvard", "pipeline"}, {"database", "dbms", "knapsack", "sorting", "cmos"}),
    ({"knapsack", "algorithm", "dynamic programming", "dijkstra", "sorting"}, {"lpc2148", "arm7", "cmos", "thevenin"}),
    ({"thevenin", "norton", "circuit", "kvl", "kcl"}, {"knapsack", "database", "arm7"}),
    ({"laplace", "transform", "ode", "signals"}, {"knapsack", "lpc2148", "cmos"}),
]


def _norm(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip().lower())


def _tokenize(text: Optional[str]) -> set[str]:
    return set(re.findall(r"[a-z0-9_]+", _norm(text)))


@dataclass(frozen=True)
class CuratedLookupResult:
    status: str  # "matched" | "not_found" | "ambiguous" | "domain_mismatch"
    card: Optional[Dict[str, Any]]
    schema_version: str
    reason: str
    pack_id: Optional[str] = None
    pack_version: Optional[str] = None
    master_reference_markdown: Optional[str] = None
    questions: Optional[List[Dict[str, Any]]] = None
    reconciliations: Optional[List[Dict[str, Any]]] = None


@lru_cache(maxsize=1)
def load_curated_library() -> Dict[str, Any]:
    return json.loads(_CARDS_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_imported_packs() -> List[Dict[str, Any]]:
    if not _PACKS_DIR.exists():
        return []
    packs: List[Dict[str, Any]] = []
    for p in sorted(_PACKS_DIR.glob("*.json")):
        packs.append(json.loads(p.read_text(encoding="utf-8")))
    return packs


def _format_source_entry(s: Any) -> str:
    if isinstance(s, str):
        return s
    if isinstance(s, dict):
        sid = s.get("id") or s.get("source_id") or ""
        loc = s.get("location") or s.get("citation") or s.get("note") or ""
        return f"{sid}: {loc}".strip(": ")
    return str(s)


def _format_fact_entry(f: Any) -> str:
    if isinstance(f, str):
        return f
    if isinstance(f, dict):
        text = f.get("text", "")
        status = f.get("status")
        return f"{text} [{status}]" if status else text
    return str(f)


def _format_misconception_entry(m: Any) -> str:
    if isinstance(m, str):
        return m
    if isinstance(m, dict):
        wrong = m.get("misconception") or m.get("wrong") or ""
        corr = m.get("correction") or m.get("truth") or ""
        return f"{wrong} -> Correction: {corr}".strip(" ->")
    return str(m)


def _extract_worked_examples(card: Dict[str, Any]) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    if card.get("worked_example"):
        out.append(("Worked Example", str(card["worked_example"])))
    for i, ex in enumerate(card.get("worked_examples", [])):
        if isinstance(ex, str):
            out.append((f"Worked Example {i + 1}", ex))
        elif isinstance(ex, dict):
            title = ex.get("title") or f"Worked Example {i + 1}"
            body_parts = []
            if ex.get("problem"):
                body_parts.append(f"**Problem:** {ex['problem']}")
            if ex.get("solution"):
                body_parts.append(f"**Solution:** {ex['solution']}")
            elif ex.get("steps"):
                body_parts.append("\n".join(f"- {st}" for st in ex["steps"]))
            if ex.get("answer"):
                body_parts.append(f"**Answer:** {ex['answer']}")
            if ex.get("status"):
                body_parts.append(f"*Verification:* `{ex['status']}`")
            out.append((title, "\n".join(body_parts)))
    return out


def list_curated_cards() -> Dict[str, Any]:
    lib = load_curated_library()
    legacy_cards = lib.get("cards", [])
    packs = load_imported_packs()

    pack_entries: List[Dict[str, Any]] = []
    total_questions = 0
    for pk in packs:
        qb = pk.get("question_bank", {})
        q_by_cid: Dict[str, int] = {}
        for q in qb.get("questions", []):
            q_by_cid[q["concept_id"]] = q_by_cid.get(q["concept_id"], 0) + 1
        total_questions += qb.get("count", 0)
        for item in pk.get("concepts", []):
            c = item["compact_card"]
            pack_entries.append({
                "concept_id": c["concept_id"],
                "title": c.get("title"),
                "pack_id": pk["pack_id"],
                "pack_version": pk["pack_version"],
                "topic_aliases": c.get("topic_aliases", []),
                "subject_aliases": c.get("subject_aliases", []),
                "sources": [_format_source_entry(s) for s in c.get("sources", [])],
                "verification_status": c.get("verification_status", "unknown"),
                "unresolved_claims_count": len(c.get("unresolved_claims", [])),
                "question_count": q_by_cid.get(c["concept_id"], 0),
            })

    legacy_entries = [
        {
            "concept_id": c["concept_id"],
            "title": (c.get("topic_aliases") or [c["concept_id"]])[0],
            "pack_id": "feasibility_pilot_v1",
            "pack_version": lib.get("schema_version", "1.1.0"),
            "topic_aliases": c.get("topic_aliases", []),
            "subject_aliases": c.get("subject_aliases", []),
            "sources": [_format_source_entry(s) for s in c.get("sources", [])],
            "verification_status": c.get("verification_status", "unknown"),
            "unresolved_claims_count": 0,
            "question_count": 0,
        }
        for c in legacy_cards
    ]

    all_entries = pack_entries + legacy_entries
    return {
        "schema_version": lib.get("schema_version", "1.1.0"),
        "audit_note": lib.get("audit_note", ""),
        "count": len(all_entries),
        "pack_concepts_count": len(pack_entries),
        "legacy_pilot_count": len(legacy_entries),
        "question_bank_count": total_questions,
        "cards": all_entries,
    }


def get_curated_card_by_id(concept_id: str) -> Optional[Dict[str, Any]]:
    target = _norm(concept_id)
    for pk in load_imported_packs():
        for item in pk.get("concepts", []):
            if _norm(item["concept_id"]) == target:
                return item["compact_card"]
    for c in load_curated_library().get("cards", []):
        if _norm(c.get("concept_id")) == target:
            return c
    return None


def _is_domain_compatible(card: Dict[str, Any], subject_name: Optional[str]) -> bool:
    if not subject_name:
        return True
    subj_norm = _norm(subject_name)
    aliases = [_norm(a) for a in card.get("subject_aliases", [])]
    if any(subj_norm == a or a in subj_norm or subj_norm in a for a in aliases):
        return True
    subj_tokens = _tokenize(subject_name)
    card_tokens = _tokenize(" ".join(card.get("subject_aliases", []) + card.get("topic_aliases", []) + [card.get("title", "")]))
    if subj_tokens & card_tokens:
        return True
    for group_a, group_b in _CONFLICTING_DOMAIN_GROUPS:
        if (card_tokens & group_a) and (subj_tokens & group_b):
            return False
        if (card_tokens & group_b) and (subj_tokens & group_a):
            return False
    return False


def _find_pack_context(concept_id: str) -> Tuple[Optional[str], Optional[str], Optional[str], List[Dict[str, Any]], List[Dict[str, Any]]]:
    for pk in load_imported_packs():
        for item in pk.get("concepts", []):
            if item["concept_id"] == concept_id:
                q_ids = set(item.get("question_ids", []))
                qs = [q for q in pk.get("question_bank", {}).get("questions", []) if q["question_id"] in q_ids]
                recons = [r for r in pk.get("reconciliations", []) if r["pack_concept_id"] == concept_id]
                return pk["pack_id"], pk["pack_version"], item.get("master_reference_markdown"), qs, recons
    return None, None, None, [], []


def match_curated_card(
    topic_title: Optional[str],
    *,
    subject_name: Optional[str] = None,
    concept_id: Optional[str] = None,
) -> CuratedLookupResult:
    lib = load_curated_library()
    ver = lib.get("schema_version", "1.1.0")
    packs = load_imported_packs()

    if concept_id:
        card = get_curated_card_by_id(concept_id)
        if not card:
            return CuratedLookupResult("not_found", None, ver, f"No curated card with concept_id '{concept_id}'.")
        if not _is_domain_compatible(card, subject_name):
            return CuratedLookupResult("domain_mismatch", None, ver, f"Curated card '{concept_id}' does not match subject '{subject_name}'.")
        pk_id, pk_ver, master_md, qs, recons = _find_pack_context(card["concept_id"])
        return CuratedLookupResult(
            "matched", card, pk_ver or ver, "Matched by canonical concept_id.",
            pack_id=pk_id, pack_version=pk_ver, master_reference_markdown=master_md, questions=qs, reconciliations=recons,
        )

    q = _norm(topic_title)
    if not q:
        return CuratedLookupResult("not_found", None, ver, "Empty topic title.")

    # Prefer imported subject packs first (avoids duplicate hits with reconciled legacy feasibility cards)
    pack_matches: List[Tuple[Dict[str, Any], Dict[str, Any]]] = []
    for pk in packs:
        for item in pk.get("concepts", []):
            c = item["compact_card"]
            candidates = [_norm(c.get("concept_id")), _norm(c.get("title"))] + [_norm(a) for a in c.get("topic_aliases", [])]
            if q in candidates and _is_domain_compatible(c, subject_name):
                pack_matches.append((pk, item))

    if len(pack_matches) == 1:
        pk, item = pack_matches[0]
        c = item["compact_card"]
        pk_id, pk_ver, master_md, qs, recons = _find_pack_context(c["concept_id"])
        return CuratedLookupResult(
            "matched", c, pk_ver or ver, f"Matched imported pack concept '{c['concept_id']}'.",
            pack_id=pk_id, pack_version=pk_ver, master_reference_markdown=master_md, questions=qs, reconciliations=recons,
        )
    if len(pack_matches) > 1:
        ids = [m[1]["concept_id"] for m in pack_matches]
        return CuratedLookupResult("ambiguous", None, ver, f"Ambiguous topic '{topic_title}' matched multiple pack concepts: {ids}.")

    # Fallback to legacy feasibility cards
    exact_matches: List[Dict[str, Any]] = []
    for c in lib.get("cards", []):
        candidates = [_norm(c.get("concept_id"))] + [_norm(a) for a in c.get("topic_aliases", [])]
        if q in candidates:
            exact_matches.append(c)

    if not exact_matches:
        return CuratedLookupResult("not_found", None, ver, f"No exact curated topic alias match for '{topic_title}'.")
    if len(exact_matches) > 1:
        ids = [m["concept_id"] for m in exact_matches]
        return CuratedLookupResult("ambiguous", None, ver, f"Ambiguous topic '{topic_title}' matched multiple cards: {ids}.")

    matched = exact_matches[0]
    if not _is_domain_compatible(matched, subject_name):
        return CuratedLookupResult(
            "domain_mismatch",
            None,
            ver,
            f"Topic '{topic_title}' matched '{matched['concept_id']}', but subject '{subject_name}' is outside its domain.",
        )
    return CuratedLookupResult("matched", matched, ver, f"Matched exact alias for '{matched['concept_id']}'.")


def get_topic_coverage_status(topic_title: str, subject_name: Optional[str] = None) -> Dict[str, Any]:
    """Reports honest pilot coverage status (DONE-PILOT, PARTIAL, TODO, RESEARCH, or uncovered)."""
    lookup = match_curated_card(topic_title, subject_name=subject_name)
    if lookup.status == "matched" and lookup.card:
        return {
            "topic": topic_title,
            "covered": True,
            "coverage_status": "DONE-PILOT" if lookup.pack_id else "PILOT-CARD",
            "concept_id": lookup.card["concept_id"],
            "verification_status": lookup.card.get("verification_status"),
            "unresolved_claims_count": len(lookup.card.get("unresolved_claims", [])),
            "pack_version": lookup.pack_version or lookup.schema_version,
        }

    q_tokens = _tokenize(topic_title)
    for pk in load_imported_packs():
        for row in pk.get("coverage_matrix", []):
            r_tokens = _tokenize(row.get("topic"))
            if q_tokens and r_tokens and len(q_tokens & r_tokens) >= max(1, min(len(q_tokens), 2)):
                return {
                    "topic": topic_title,
                    "covered": False,
                    "coverage_status": row["status"],
                    "planned_concept_id": row["concept_id"],
                    "unit_group": row["unit_group"],
                    "message": f"Topic '{topic_title}' is marked '{row['status']}' in {pk['pack_version']}; no curated content is fabricated.",
                }

    return {
        "topic": topic_title,
        "covered": False,
        "coverage_status": "UNCOVERED",
        "message": f"No curated reference card covers '{topic_title}'.",
    }


def check_card_sufficiency(card: Dict[str, Any], requested_text: Optional[str]) -> Tuple[bool, str]:
    """Conservatively checks if a request asks for concepts absent from the card."""
    if not requested_text or not requested_text.strip():
        return True, ""
    req_tokens = _tokenize(requested_text)
    stopwords = {
        "explain", "notes", "exam", "oriented", "summary", "only", "using", "with", "for",
        "and", "the", "this", "topic", "show", "give", "key", "points", "custom", "focus",
        "on", "in", "of", "to", "a", "an", "what", "are", "is", "how", "why",
    }
    meaningful = req_tokens - stopwords
    if not meaningful:
        return True, ""
    blob_parts = [
        card.get("concept_id", ""),
        card.get("title", ""),
        *card.get("topic_aliases", []),
        *card.get("subject_aliases", []),
        *[_format_fact_entry(f) for f in card.get("core_facts", [])],
        str(card.get("working_principle_or_algorithm", "")),
        *[ex[1] for ex in _extract_worked_examples(card)],
        *[f"{e.get('equation', '')} {e.get('conditions', '')}" for e in card.get("equations_and_applicability", [])],
    ]
    card_tokens = _tokenize(" ".join(blob_parts))
    if not (meaningful & card_tokens):
        display_name = card.get("title") or (card.get("topic_aliases") or [card["concept_id"]])[0]
        return (
            False,
            f"Curated card '{card['concept_id']}' does not cover '{requested_text.strip()}'. "
            f"Showing available verified reference material for '{display_name}' without fabricating missing topics.",
        )
    return True, ""


def is_ai_inference_unavailable_for_student(session: Any, student_id: int) -> bool:
    """Returns True when AI providers are unavailable, shared AI is disabled, or student quota is exhausted."""
    try:
        from app.core.config import settings
        from app.services.ai.quota_manager import AIQuotaManager
        from app.services.ai.router import AIRouter
        from app.services.ai.types import AIMode

        mode = AIRouter.get_execution_mode()
        if mode == AIMode.UNAVAILABLE:
            return True
        if mode == AIMode.MOCK:
            return False

        if (getattr(settings, "DEPLOYMENT_MODE", "personal_local") or "").strip().lower() == "hosted_beta":
            from sqlmodel import select
            from app.models import HostedRuntimeConfig
            cfg = session.exec(select(HostedRuntimeConfig)).first()
            if cfg and not getattr(cfg, "shared_ai_enabled", False):
                return True

        snap = AIQuotaManager.get_student_quota_snapshot(session, student_id)
        ops_rem = snap.get("operations_remaining")
        tok_rem = snap.get("tokens_remaining")
        if (ops_rem is not None and ops_rem <= 0) or (tok_rem is not None and tok_rem <= 0):
            return True
    except Exception:
        return False
    return False


def try_direct_curated_lookup(
    *,
    session: Any,
    student_id: int,
    topic_title: Optional[str],
    subject_name: Optional[str],
    grounding_mode: str,
    custom_instruction: Optional[str] = None,
) -> Tuple[Optional[CuratedLookupResult], Optional[str]]:
    """Checks whether a request should be served deterministically from curated knowledge."""
    if grounding_mode == "selected_sources":
        return None, None
    force_curated = grounding_mode == "curated_only"
    if not force_curated and not is_ai_inference_unavailable_for_student(session, student_id):
        return None, None

    lookup = match_curated_card(topic_title, subject_name=subject_name)
    if lookup.status != "matched" or not lookup.card:
        return (lookup if force_curated else None), None

    sufficient, insuff_msg = check_card_sufficiency(lookup.card, custom_instruction)
    return lookup, (None if sufficient else insuff_msg)


def _format_fact_with_attribution(fact: Any, tag: str) -> str:
    """Preserves claim-level verification labels and never attaches source tags to unverified claims."""
    if isinstance(fact, str):
        return f"{fact} {tag}"
    if isinstance(fact, dict):
        text = fact.get("text", "")
        status = (fact.get("status") or "").strip()
        src = (fact.get("source") or "").strip()
        if "unverified" in status.lower():
            return f"{text} [`{status}` — not primary-source verified]"
        src_note = f" ({src})" if src else ""
        return f"{text} [`{status}`{src_note}] {tag}" if status else f"{text} {tag}"
    return str(fact)


def get_authoritative_grounding_facts(card: Dict[str, Any]) -> List[str]:
    """Returns ONLY verified/corroborated/derived facts for AI grounding (excludes unverified & unresolved claims)."""
    out: List[str] = []
    for fact in card.get("core_facts", []):
        if isinstance(fact, str):
            out.append(fact)
        elif isinstance(fact, dict):
            status = (fact.get("status") or "").lower()
            if "unverified" not in status:
                out.append(_format_fact_entry(fact))
    return out


def _card_citation_tag(card: Dict[str, Any]) -> str:
    return f"[K-{card['concept_id']}]"


def render_curated_topic_explanation(
    card: Dict[str, Any],
    *,
    subject_name: str,
    mode: str = "detailed",
    schema_version: str = "1.1.0",
    insufficiency_note: Optional[str] = None,
    master_reference_markdown: Optional[str] = None,
) -> TopicExplanationResponse:
    tag = _card_citation_tag(card)
    title = card.get("title") or (card.get("topic_aliases") or [card["concept_id"]])[0]
    sources_str = "; ".join(_format_source_entry(s) for s in card.get("sources", []))

    overview_parts = [f"Reference baseline for {title} ({subject_name}) {tag}."]
    if insufficiency_note:
        overview_parts.append(f"Coverage notice: {insufficiency_note}")
    overview_parts.append(str(card.get("working_principle_or_algorithm", "")))

    sections: List[ExplanationSection] = [
        ExplanationSection(
            heading="Core Facts & Verification Labels",
            content="\n".join(f"- {_format_fact_with_attribution(fact, tag)}" for fact in card.get("core_facts", [])),
        ),
    ]
    eqs = card.get("equations_and_applicability", [])
    if eqs:
        eq_lines = [
            f"- `${e['equation']}$` — *Conditions:* {e.get('conditions', 'See source')} {tag}"
            for e in eqs
        ]
        sections.append(ExplanationSection(heading="Key Equations & Applicability", content="\n".join(eq_lines)))

    unresolved = card.get("unresolved_claims", [])
    if unresolved:
        sections.append(
            ExplanationSection(
                heading="Partial Coverage & Open Verification Items",
                content="\n".join(f"- {u}" for u in unresolved),
            )
        )

    if sources_str:
        sections.append(
            ExplanationSection(
                heading="Source References & Audit Status",
                content=f"Verification status: `{card.get('verification_status', 'audited')}` (v{schema_version}). Sources: {sources_str}.",
            )
        )

    examples = [
        ExplanationExample(type="worked", title=ex_title, description=f"{ex_body} {tag}")
        for ex_title, ex_body in _extract_worked_examples(card)
    ] or [
        ExplanationExample(type="conceptual", title=title, description=f"{card.get('working_principle_or_algorithm', '')} {tag}")
    ]

    key_points = [f"{_format_fact_entry(fact)} {tag}" for fact in card.get("core_facts", [])[:4]]
    for pitfall in card.get("common_misconceptions", [])[:2]:
        key_points.append(f"Avoid misconception: {_format_misconception_entry(pitfall)} {tag}")

    return TopicExplanationResponse(
        title=title,
        mode=mode,
        overview=" ".join(p for p in overview_parts if p).strip(),
        sections=sections,
        examples=examples,
        key_points=key_points,
        approach_used=f"Curated reference baseline (v{schema_version}, no AI inference)",
    )


def render_curated_note(
    card: Dict[str, Any],
    *,
    subject_name: str,
    unit_title: str,
    note_type: str = "exam_oriented",
    schema_version: str = "1.1.0",
    insufficiency_note: Optional[str] = None,
) -> StructuredNoteContent:
    tag = _card_citation_tag(card)
    title = card.get("title") or (card.get("topic_aliases") or [card["concept_id"]])[0]
    sources_str = "; ".join(_format_source_entry(s) for s in card.get("sources", []))

    summary_parts = [str(card.get("working_principle_or_algorithm", ""))]
    if insufficiency_note:
        summary_parts.insert(0, f"[Partial coverage notice] {insufficiency_note}")

    sections = [
        NoteSection(
            heading="Core Reference Facts",
            content="\n".join(f"- {_format_fact_with_attribution(fact, tag)}" for fact in card.get("core_facts", [])),
            subsections=[],
        ),
    ]
    for ex_title, ex_body in _extract_worked_examples(card):
        sections.append(NoteSection(heading=ex_title, content=f"{ex_body} {tag}", subsections=[]))

    if card.get("unresolved_claims"):
        sections.append(
            NoteSection(
                heading="Unresolved / Unverified Claims",
                content="\n".join(f"- {u}" for u in card["unresolved_claims"]),
                subsections=[],
            )
        )
    if sources_str:
        sections.append(
            NoteSection(
                heading="Source References",
                content=f"Version {schema_version} ({card.get('verification_status', 'audited')}): {sources_str}",
                subsections=[],
            )
        )

    formulas = [
        NoteFormulaItem(
            name=f"Equation {i + 1}",
            formula=e["equation"],
            variable_definitions=[],
            units_or_notes=e.get("conditions"),
        )
        for i, e in enumerate(card.get("equations_and_applicability", []))
    ]

    definitions = [
        NoteDefinitionItem(
            term=f"Misconception {i + 1}",
            definition=_format_misconception_entry(m),
            context_or_example=f"Curated pitfall {tag}",
        )
        for i, m in enumerate(card.get("common_misconceptions", []))
    ]

    takeaways = [f"{_format_fact_entry(fact)} {tag}" for fact in card.get("core_facts", [])[:6]]

    return StructuredNoteContent(
        title=title,
        subtitle=f"{subject_name} — {unit_title} (Curated Reference Baseline)",
        summary=" ".join(p for p in summary_parts if p).strip(),
        note_type=note_type,  # type: ignore[arg-type]
        sections=sections,
        qa_pairs=[],
        definitions=definitions,
        formulas=formulas,
        key_takeaways=takeaways,
        custom_notes_metadata=f"curated_baseline:v{schema_version}:{card['concept_id']}",
    )


def render_curated_visual_revision(
    card: Dict[str, Any],
    *,
    subject_name: str,
    visual_format: str = "exam_ready_sheet",
    detail_level: str = "standard",
    schema_version: str = "1.1.0",
    insufficiency_note: Optional[str] = None,
) -> VisualRevisionContent:
    tag = _card_citation_tag(card)
    title = card.get("title") or (card.get("topic_aliases") or [card["concept_id"]])[0]
    blocks: List[VisualBlock] = []
    idx = 1

    def next_id() -> str:
        nonlocal idx
        bid = f"blk-{idx}"
        idx += 1
        return bid

    diag_spec = card.get("diagram_spec") or {}
    pid = diag_spec.get("verified_primitive_id")
    if pid and pid in _VERIFIED_PRIMITIVE_INFO:
        p_title, p_caption = _VERIFIED_PRIMITIVE_INFO[pid]
        blocks.append(
            VerifiedDiagramBlock(
                id=next_id(),
                primitive_id=pid,  # type: ignore[arg-type]
                title=p_title,
                caption=p_caption,
                layout_hint="full",
            )
        )
        if pid in _DETERMINISTIC_TRUTH_TABLES:
            tt_title, tt_headers, tt_rows = _DETERMINISTIC_TRUTH_TABLES[pid]
            blocks.append(
                NumericalTableBlock(
                    id=next_id(),
                    title=tt_title,
                    headers=tt_headers,
                    rows=tt_rows,
                    units_note="Logic 1 = VDD, Logic 0 = GND",
                    highlight_last_row=False,
                    layout_hint="full",
                )
            )

    if insufficiency_note:
        blocks.append(TextBlock(id=next_id(), title="Coverage Notice", content=insufficiency_note, layout_hint="full"))

    blocks.append(
        TextBlock(
            id=next_id(),
            title="Working Principle",
            content=f"{card.get('working_principle_or_algorithm', '')} {tag}"[:1450],
            layout_hint="full",
        )
    )

    for i, eq in enumerate(card.get("equations_and_applicability", [])):
        blocks.append(
            FormulaBlock(
                id=next_id(),
                title=f"Formula {i + 1}",
                expression=eq["equation"][:500],
                assumptions=[eq["conditions"][:200]] if eq.get("conditions") else [],
                applicability=eq.get("conditions", "")[:240] or None,
                layout_hint="half",
            )
        )

    for ex_title, ex_body in _extract_worked_examples(card)[:2]:
        blocks.append(TextBlock(id=next_id(), title=ex_title[:120], content=f"{ex_body} {tag}"[:1450], layout_hint="full"))

    tips = [f"{_format_misconception_entry(m)} {tag}"[:300] for m in card.get("common_misconceptions", [])]
    if not tips:
        tips = [f"{_format_fact_entry(f)} {tag}"[:300] for f in card.get("core_facts", [])[:3]]
    if tips:
        blocks.append(ExamTipBlock(id=next_id(), title="Common Misconceptions & Exam Tips", tips=tips, layout_hint="full"))

    return VisualRevisionContent(
        schema_version="1.0",
        title=title[:140],
        subtitle=f"{subject_name} — Curated Reference Baseline (v{schema_version})",
        visual_format=visual_format,  # type: ignore[arg-type]
        detail_level=detail_level,  # type: ignore[arg-type]
        learning_objective=f"Curated baseline reference for {title} ({tag}).",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title=title[:120],
                layout_mode="infographic_grid",
                blocks=blocks,
            )
        ],
    )


def get_curated_questions(concept_id: Optional[str] = None, *, reveal_answers: bool = False) -> List[Dict[str, Any]]:
    """Returns prepared practice questions (explicitly non-PYQ) with zero AI calls."""
    out: List[Dict[str, Any]] = []
    target = _norm(concept_id) if concept_id else None
    for pk in load_imported_packs():
        for q in pk.get("question_bank", {}).get("questions", []):
            if target and _norm(q.get("concept_id")) != target:
                continue
            item = {
                "question_id": q["question_id"],
                "concept_id": q["concept_id"],
                "type": q["type"],
                "marks": q["marks"],
                "difficulty": q["difficulty"],
                "question": q["question"],
                "origin": q.get("origin", "synthetic_pack_question"),
                "is_pyq": False,
                "verification_status": q.get("verification_status", "unverified"),
            }
            if reveal_answers:
                item["reference_answer"] = q.get("reference_answer")
                item["expected_answer_points"] = q.get("expected_answer_points", [])
                item["marking_rubric"] = q.get("marking_rubric", [])
            out.append(item)
    return out


def _extract_numeric_tokens(text: str) -> List[float]:
    """Extracts numeric values (hex literals and decimal/float numbers) for tolerance evaluation."""
    vals: List[float] = []
    for hx in re.findall(r"0x[0-9a-fA-F]+", text):
        try:
            vals.append(float(int(hx, 16)))
        except ValueError:
            pass
    cleaned = re.sub(r"0x[0-9a-fA-F]+", " ", text)
    for num in re.findall(r"(?<![a-zA-Z_])[-+]?\d+(?:\.\d+)?", cleaned):
        try:
            vals.append(float(num))
        except ValueError:
            pass
    return vals


def evaluate_curated_answer_deterministic(question_id: str, student_answer: str) -> Optional[Dict[str, Any]]:
    """Deterministic evaluator: exact/tolerance for numerical/objective; non-authoritative self-check for subjective."""
    target = _norm(question_id)
    found_q: Optional[Dict[str, Any]] = None
    for pk in load_imported_packs():
        for q in pk.get("question_bank", {}).get("questions", []):
            if _norm(q.get("question_id")) == target:
                found_q = q
                break
        if found_q:
            break
    if not found_q:
        return None

    qtype = (found_q.get("type") or "").lower()
    max_marks = float(found_q.get("marks", 1))
    points = found_q.get("expected_answer_points", [])

    if qtype in ("numerical", "objective", "mcq"):
        num_sol = found_q.get("numerical_solution") or {}
        target_str = str(num_sol.get("answer") or found_q.get("reference_answer") or "")
        target_nums = _extract_numeric_tokens(target_str)
        student_nums = _extract_numeric_tokens(student_answer)

        matched_vals: List[str] = []
        missing_vals: List[str] = []
        for tv in target_nums:
            tol = 0.0 if tv.is_integer() and abs(tv) > 1000 else max(0.01, abs(tv) * 0.02)
            if any(abs(sv - tv) <= tol for sv in student_nums):
                matched_vals.append(str(tv))
            else:
                missing_vals.append(str(tv))

        if target_nums:
            ratio = len(matched_vals) / len(target_nums)
            awarded = round(max_marks * ratio * 2) / 2
        else:
            exact = _norm(student_answer) == _norm(target_str)
            awarded = max_marks if exact else 0.0

        return {
            "question_id": found_q["question_id"],
            "concept_id": found_q["concept_id"],
            "evaluation_mode": "numeric_tolerance",
            "is_authoritative": True,
            "awarded_marks": awarded,
            "max_marks": max_marks,
            "matched_points": matched_vals,
            "missing_points": missing_vals,
            "advisory_note": "Evaluated against numerical solution values (exact integer/hex or ±2% / ±0.01 tolerance).",
            "reference_answer": found_q.get("reference_answer"),
            "marking_rubric": found_q.get("marking_rubric", []),
            "provenance": "curated_deterministic_eval",
            "is_pyq": False,
        }

    # Subjective / descriptive questions: non-authoritative rubric self-check only
    ans_tokens = _tokenize(student_answer)
    matched_points: List[str] = []
    missing_points: List[str] = []
    for pt in points:
        pt_tokens = {t for t in _tokenize(pt) if len(t) >= 3}
        if not pt_tokens:
            continue
        overlap = len(ans_tokens & pt_tokens)
        threshold = 1 if len(pt_tokens) <= 2 else max(2, len(pt_tokens) // 3)
        if overlap >= threshold:
            matched_points.append(pt)
        else:
            missing_points.append(pt)

    return {
        "question_id": found_q["question_id"],
        "concept_id": found_q["concept_id"],
        "evaluation_mode": "rubric_self_check",
        "is_authoritative": False,
        "awarded_marks": None,
        "max_marks": max_marks,
        "matched_points": matched_points,
        "missing_points": missing_points,
        "advisory_note": "Non-authoritative rubric self-check only. Compare your answer against the reference answer and marking rubric.",
        "reference_answer": found_q.get("reference_answer"),
        "marking_rubric": found_q.get("marking_rubric", []),
        "provenance": "curated_rubric_self_check",
        "is_pyq": False,
    }
