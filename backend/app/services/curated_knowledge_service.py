"""Minimal Shared Read-Only Curated Knowledge Library & Deterministic Renderer.

Provides:
- Versioned, read-only loading of `app/data/curated_knowledge_cards.json`
- Canonical concept_id & exact topic-alias matching (no fuzzy/vector guessing)
- Conservative domain-aware filtering & ambiguous-topic rejection
- Explicit insufficient-evidence detection
- Deterministic, zero-inference rendering into canonical Learn, Notes, and
  Visual Revision schemas with `provenance="curated_baseline"`.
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
    DefinitionBlock,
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

_CARDS_FILE = pathlib.Path(__file__).resolve().parent.parent / "data" / "curated_knowledge_cards.json"

_CONFLICTING_DOMAIN_GROUPS: List[Tuple[set[str], set[str]]] = [
    ({"cmos", "vlsi", "mosfet", "nand", "nor", "inverter", "digital"}, {"operating system", "database", "dbms", "networking", "laplace"}),
    ({"arm7", "lpc2148", "adc", "embedded", "microcontroller", "interrupt"}, {"database", "dbms", "knapsack", "sorting", "cmos"}),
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


@lru_cache(maxsize=1)
def load_curated_library() -> Dict[str, Any]:
    data = json.loads(_CARDS_FILE.read_text(encoding="utf-8"))
    return data


def list_curated_cards() -> Dict[str, Any]:
    lib = load_curated_library()
    cards = lib.get("cards", [])
    return {
        "schema_version": lib.get("schema_version", "1.0.0"),
        "audit_note": lib.get("audit_note", ""),
        "count": len(cards),
        "cards": [
            {
                "concept_id": c["concept_id"],
                "topic_aliases": c.get("topic_aliases", []),
                "subject_aliases": c.get("subject_aliases", []),
                "sources": c.get("sources", []),
                "verification_status": c.get("verification_status", "unknown"),
            }
            for c in cards
        ],
    }


def get_curated_card_by_id(concept_id: str) -> Optional[Dict[str, Any]]:
    target = _norm(concept_id)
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
    card_tokens = _tokenize(" ".join(card.get("subject_aliases", []) + card.get("topic_aliases", [])))
    if subj_tokens & card_tokens:
        return True
    for group_a, group_b in _CONFLICTING_DOMAIN_GROUPS:
        if (card_tokens & group_a) and (subj_tokens & group_b):
            return False
        if (card_tokens & group_b) and (subj_tokens & group_a):
            return False
    # Conservative: if subject_name is provided and shares zero tokens with subject_aliases, reject
    return False


def match_curated_card(
    topic_title: Optional[str],
    *,
    subject_name: Optional[str] = None,
    concept_id: Optional[str] = None,
) -> CuratedLookupResult:
    lib = load_curated_library()
    ver = lib.get("schema_version", "1.0.0")
    cards = lib.get("cards", [])

    if concept_id:
        card = get_curated_card_by_id(concept_id)
        if not card:
            return CuratedLookupResult("not_found", None, ver, f"No curated card with concept_id '{concept_id}'.")
        if not _is_domain_compatible(card, subject_name):
            return CuratedLookupResult("domain_mismatch", None, ver, f"Curated card '{concept_id}' does not match subject '{subject_name}'.")
        return CuratedLookupResult("matched", card, ver, "Matched by canonical concept_id.")

    q = _norm(topic_title)
    if not q:
        return CuratedLookupResult("not_found", None, ver, "Empty topic title.")

    exact_matches: List[Dict[str, Any]] = []
    for c in cards:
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


def check_card_sufficiency(card: Dict[str, Any], requested_text: Optional[str]) -> Tuple[bool, str]:
    """Conservatively checks if a request asks for concepts absent from the card."""
    if not requested_text or not requested_text.strip():
        return True, ""
    req_tokens = _tokenize(requested_text)
    # Remove common generic instruction words
    stopwords = {
        "explain", "notes", "exam", "oriented", "summary", "only", "using", "with", "for",
        "and", "the", "this", "topic", "show", "give", "key", "points", "custom", "focus",
        "on", "in", "of", "to", "a", "an", "what", "are", "is", "how", "why",
    }
    meaningful = req_tokens - stopwords
    if not meaningful:
        return True, ""
    card_blob = " ".join(
        [card.get("concept_id", "")]
        + card.get("topic_aliases", [])
        + card.get("subject_aliases", [])
        + card.get("core_facts", [])
        + [card.get("working_principle_or_algorithm", ""), card.get("worked_example", "")]
        + [e.get("equation", "") + " " + e.get("conditions", "") for e in card.get("equations_and_applicability", [])]
    )
    card_tokens = _tokenize(card_blob)
    overlap = meaningful & card_tokens
    if not overlap:
        return (
            False,
            f"Curated card '{card['concept_id']}' does not cover '{requested_text.strip()}'. "
            f"Showing available verified reference material for '{card['topic_aliases'][0]}' without fabricating missing topics.",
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

        # In hosted mode, check if shared AI is disabled (and no student BYOK override)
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


def _card_citation_tag(card: Dict[str, Any]) -> str:
    return f"[K-{card['concept_id']}]"


def render_curated_topic_explanation(
    card: Dict[str, Any],
    *,
    subject_name: str,
    mode: str = "detailed",
    schema_version: str = "1.1.0",
    insufficiency_note: Optional[str] = None,
) -> TopicExplanationResponse:
    tag = _card_citation_tag(card)
    title = card["topic_aliases"][0] if card.get("topic_aliases") else card["concept_id"]
    sources_str = "; ".join(card.get("sources", []))

    overview_parts = [f"Verified baseline reference for {title} ({subject_name}) {tag}."]
    if insufficiency_note:
        overview_parts.append(f"Note on coverage: {insufficiency_note}")
    overview_parts.append(card.get("working_principle_or_algorithm", ""))

    sections: List[ExplanationSection] = [
        ExplanationSection(
            heading="Core Facts & Principles",
            content="\n".join(f"- {fact} {tag}" for fact in card.get("core_facts", [])),
        ),
    ]
    eqs = card.get("equations_and_applicability", [])
    if eqs:
        eq_lines = [
            f"- `${e['equation']}$` — *Conditions:* {e['conditions']} {tag}"
            for e in eqs
        ]
        sections.append(ExplanationSection(heading="Key Equations & Applicability", content="\n".join(eq_lines)))

    if sources_str:
        sections.append(
            ExplanationSection(
                heading="Source References & Verification",
                content=f"Verification status: `{card.get('verification_status', 'audited')}` (Library v{schema_version}). Sources: {sources_str}.",
            )
        )

    examples = [
        ExplanationExample(
            type="worked",
            title=f"Worked Example: {title}",
            description=f"{card.get('worked_example', 'No worked example provided.')} {tag}",
        )
    ]

    key_points = [f"{fact} {tag}" for fact in card.get("core_facts", [])[:4]]
    for pitfall in card.get("common_misconceptions", [])[:2]:
        key_points.append(f"Avoid misconception: {pitfall} {tag}")

    return TopicExplanationResponse(
        title=title,
        mode=mode,
        overview=" ".join(p for p in overview_parts if p).strip(),
        sections=sections,
        examples=examples,
        key_points=key_points,
        approach_used=f"Curated verified baseline (v{schema_version}, no AI inference)",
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
    title = card["topic_aliases"][0] if card.get("topic_aliases") else card["concept_id"]
    sources_str = "; ".join(card.get("sources", []))

    summary_parts = [card.get("working_principle_or_algorithm", "")]
    if insufficiency_note:
        summary_parts.insert(0, f"[Partial coverage notice] {insufficiency_note}")

    sections = [
        NoteSection(
            heading="Core Reference Facts",
            content="\n".join(f"- {fact} {tag}" for fact in card.get("core_facts", [])),
            subsections=[],
        ),
        NoteSection(
            heading="Worked Example",
            content=f"{card.get('worked_example', '')} {tag}",
            subsections=[],
        ),
    ]
    if sources_str:
        sections.append(
            NoteSection(
                heading="Source References",
                content=f"Library v{schema_version} ({card.get('verification_status', 'audited')}): {sources_str}",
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
            definition=m,
            context_or_example=f"Verified pitfall {tag}",
        )
        for i, m in enumerate(card.get("common_misconceptions", []))
    ]

    takeaways = [f"{fact} {tag}" for fact in card.get("core_facts", [])]

    return StructuredNoteContent(
        title=title,
        subtitle=f"{subject_name} — {unit_title} (Verified Curated Baseline)",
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
    title = card["topic_aliases"][0] if card.get("topic_aliases") else card["concept_id"]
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
        blocks.append(
            TextBlock(
                id=next_id(),
                title="Coverage Notice",
                content=insufficiency_note,
                layout_hint="full",
            )
        )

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

    if card.get("worked_example"):
        blocks.append(
            TextBlock(
                id=next_id(),
                title="Worked Example",
                content=f"{card['worked_example']} {tag}"[:1450],
                layout_hint="full",
            )
        )

    tips = [f"{m} {tag}"[:300] for m in card.get("common_misconceptions", [])]
    if not tips:
        tips = [f"{f} {tag}"[:300] for f in card.get("core_facts", [])[:3]]
    if tips:
        blocks.append(
            ExamTipBlock(
                id=next_id(),
                title="Common Misconceptions & Exam Tips",
                tips=tips,
                layout_hint="full",
            )
        )

    return VisualRevisionContent(
        schema_version="1.0",
        title=title[:140],
        subtitle=f"{subject_name} — Verified Curated Baseline (v{schema_version})",
        visual_format=visual_format,  # type: ignore[arg-type]
        detail_level=detail_level,  # type: ignore[arg-type]
        learning_objective=f"Verified baseline reference for {title} ({tag}).",
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title=title[:120],
                layout_mode="infographic_grid",
                blocks=blocks,
            )
        ],
    )
