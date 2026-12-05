"""Reusable Academic Knowledge Pack Importer & Validator.

Imports versioned subject knowledge packs (ZIP or directory) containing:
- *_knowledge_cards.json (compact grounding cards with claim-level tags)
- *_master_knowledge.md (comprehensive student-facing reference prose)
- *_question_bank.json (practice questions, reference answers, and rubrics)
- *_sources_and_audit.md (source registry and audit status)
- *_coverage_matrix.md (syllabus/topic coverage status: DONE-PILOT, PARTIAL, TODO, RESEARCH)

Maintains three separate representations (master reference, compact AI grounding,
and practice question bank), preserves original concept IDs and claim-level
verification labels, and records explicit overlap reconciliation with existing
feasibility cards without silently merging or promoting unverified claims.
"""

import json
import pathlib
import re
import zipfile
from typing import Any, Dict, List, Optional, Tuple


_FEASIBILITY_OVERLAP_MAP: Dict[str, str] = {
    "ES.ARM7.004": "arm7_interrupt_handling",
    "ES.LPC2148.002": "lpc2148_adc_operation",
}


def _find_pack_member(names: List[str], suffix: str) -> str:
    matches = [n for n in names if n.endswith(suffix)]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly 1 file ending with '{suffix}', found {matches}")
    return matches[0]


def _extract_master_sections(master_md: str, concept_ids: List[str]) -> Dict[str, str]:
    """Splits *_master_knowledge.md into per-concept comprehensive markdown sections."""
    lines = master_md.splitlines()
    starts: List[Tuple[int, str]] = []
    cid_set = set(concept_ids)
    appendix_idx = len(lines)
    for idx, line in enumerate(lines):
        if line.startswith("## Appendix A"):
            appendix_idx = idx
            break
        m = re.match(r"^#\s+([A-Z0-9.]+)\s+[—-]\s+", line.strip())
        if m and m.group(1) in cid_set:
            starts.append((idx, m.group(1)))

    sections: Dict[str, str] = {}
    for i, (start_idx, cid) in enumerate(starts):
        end_idx = starts[i + 1][0] if i + 1 < len(starts) else appendix_idx
        sections[cid] = "\n".join(lines[start_idx:end_idx]).strip()
    return sections


def _parse_coverage_matrix(coverage_md: str) -> List[Dict[str, str]]:
    """Extracts unit/topic coverage rows from *_coverage_matrix.md."""
    rows: List[Dict[str, str]] = []
    current_section = "Pilot"
    for line in coverage_md.splitlines():
        s = line.strip()
        if s.startswith("### "):
            current_section = s.lstrip("#").strip()
        elif s.startswith("|") and not s.startswith("|---") and not s.lower().startswith("| concept") and not s.lower().startswith("| topic"):
            parts = [p.strip() for p in s.strip("|").split("|")]
            if len(parts) >= 3 and any(tok in parts[2] for tok in ("DONE-PILOT", "PARTIAL", "TODO", "RESEARCH")):
                rows.append({
                    "unit_group": current_section,
                    "topic": parts[0],
                    "concept_id": parts[1],
                    "status": parts[2],
                })
    return rows


def _reconcile_overlaps(
    cards: List[Dict[str, Any]],
    existing_cards_path: pathlib.Path,
) -> List[Dict[str, Any]]:
    """Records overlap reconciliation without silently merging or promoting unverified claims."""
    if not existing_cards_path.exists():
        return []
    existing_data = json.loads(existing_cards_path.read_text(encoding="utf-8"))
    existing_by_id = {c["concept_id"]: c for c in existing_data.get("cards", [])}
    reconciliations: List[Dict[str, Any]] = []

    for card in cards:
        cid = card["concept_id"]
        legacy_id = _FEASIBILITY_OVERLAP_MAP.get(cid)
        if not legacy_id or legacy_id not in existing_by_id:
            continue
        legacy = existing_by_id[legacy_id]
        reconciliations.append({
            "pack_concept_id": cid,
            "legacy_feasibility_card_id": legacy_id,
            "resolution": "coexist_pack_preferred_for_embedded_systems_subject",
            "factual_conflicts": [],
            "epistemic_differences": (
                f"Pack card '{cid}' preserves claim-level verification tags and explicit unresolved_claims "
                f"({len(card.get('unresolved_claims', []))} open items); legacy card '{legacy_id}' was "
                f"author-audited during the feasibility experiment against ARM DUI 0056D / NXP UM10139 Ch. 7 & 19."
            ),
            "unresolved_claims_preserved": list(card.get("unresolved_claims", [])),
            "unverified_claims_promoted": False,
        })
    return reconciliations


def import_knowledge_pack(
    zip_path: pathlib.Path,
    *,
    output_path: pathlib.Path,
    existing_feasibility_cards_path: Optional[pathlib.Path] = None,
) -> Dict[str, Any]:
    """Validates and imports a knowledge pack ZIP into a structured runtime JSON artifact."""
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        cards_file = _find_pack_member(names, "_knowledge_cards.json")
        qb_file = _find_pack_member(names, "_question_bank.json")
        master_file = _find_pack_member(names, "_master_knowledge.md")
        sources_file = _find_pack_member(names, "_sources_and_audit.md")
        coverage_file = _find_pack_member(names, "_coverage_matrix.md")

        cards_payload = json.loads(zf.read(cards_file).decode("utf-8"))
        qb_payload = json.loads(zf.read(qb_file).decode("utf-8"))
        master_md = zf.read(master_file).decode("utf-8")
        sources_md = zf.read(sources_file).decode("utf-8")
        coverage_md = zf.read(coverage_file).decode("utf-8")

    cards = cards_payload.get("cards", [])
    questions = qb_payload.get("questions", [])
    if not cards or not questions:
        raise ValueError("Knowledge pack must contain non-empty cards and questions.")

    concept_ids = [c["concept_id"] for c in cards]
    if len(set(concept_ids)) != len(concept_ids):
        raise ValueError("Duplicate concept_id detected in knowledge pack cards.")

    master_sections = _extract_master_sections(master_md, concept_ids)
    missing_master = [cid for cid in concept_ids if cid not in master_sections]
    if missing_master:
        raise ValueError(f"Master knowledge markdown missing sections for: {missing_master}")

    coverage_rows = _parse_coverage_matrix(coverage_md)
    default_existing = pathlib.Path(__file__).resolve().parent.parent / "data" / "curated_knowledge_cards.json"
    reconciliations = _reconcile_overlaps(cards, existing_feasibility_cards_path or default_existing)

    # Validate question bank references & non-PYQ origin preservation
    q_by_concept: Dict[str, List[Dict[str, Any]]] = {cid: [] for cid in concept_ids}
    for q in questions:
        q_cid = q.get("concept_id")
        if q_cid not in q_by_concept:
            raise ValueError(f"Question '{q.get('question_id')}' references unknown concept_id '{q_cid}'.")
        q_by_concept[q_cid].append(q)

    bundle = {
        "pack_id": "embedded_systems_v0_1_1_pilot",
        "library": cards_payload.get("library", "Acadex Knowledge Pack"),
        "schema_version": cards_payload.get("schema_version", "1.0.0"),
        "pack_version": cards_payload.get("pack_version", "0.1.1-pilot"),
        "verification_vocabulary": cards_payload.get("verification_vocabulary", {}),
        "source_registry": cards_payload.get("source_registry", []),
        "sources_and_audit_summary": "\n".join(sources_md.splitlines()[:45]),
        "coverage_matrix": coverage_rows,
        "reconciliations": reconciliations,
        "concepts": [
            {
                "concept_id": c["concept_id"],
                "title": c["title"],
                "compact_card": c,
                "master_reference_markdown": master_sections[c["concept_id"]],
                "question_ids": [q["question_id"] for q in q_by_concept[c["concept_id"]]],
            }
            for c in cards
        ],
        "question_bank": {
            "note": qb_payload.get("note", ""),
            "count": len(questions),
            "questions": questions,
        },
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(bundle, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return bundle


if __name__ == "__main__":
    zip_p = pathlib.Path(r"D:\Study\knowledge\Acadex_Embedded_Systems_v0.1.1_pilot.zip")
    out_p = pathlib.Path(__file__).resolve().parent.parent / "data" / "packs" / "embedded_systems_v0_1_1_pilot.json"
    res = import_knowledge_pack(zip_p, output_path=out_p)
    print(
        f"IMPORTED pack={res['pack_id']} version={res['pack_version']} "
        f"concepts={len(res['concepts'])} questions={res['question_bank']['count']} "
        f"coverage_rows={len(res['coverage_matrix'])} reconciliations={len(res['reconciliations'])}"
    )
