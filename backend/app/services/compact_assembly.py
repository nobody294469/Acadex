"""Deterministic assembly from compact AI outputs to canonical Acadex schemas.

Preserves all canonical Pydantic contracts (`TopicExplanationResponse`,
`StructuredNoteContent`, `VisualRevisionContent`) and frontend renderers
without asking the LLM to emit layout metadata, IDs, or deterministic tables.
"""

from typing import Dict, List, Optional, Tuple

from app.schemas.compact_ai import (
    CompactExplanationAI,
    CompactNoteAI,
    CompactVisualRevisionAI,
)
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
    VerifiedDiagramBlock,
    VerifiedPrimitiveID,
    VisualBlock,
    VisualRevisionContent,
    VisualRevisionPage,
    WorkedExampleBlock,
    WorkedStep,
)

_VERIFIED_PRIMITIVE_INFO: Dict[str, Tuple[str, str]] = {
    "cmos_inverter": (
        "Static CMOS Inverter Topology",
        "Conceptual pull-up PMOS and pull-down NMOS complementary switching network.",
    ),
    "cmos_nand_2": (
        "2-Input CMOS NAND Topology",
        "Parallel PMOS pull-up network and series NMOS pull-down network for Y = (A · B)'.",
    ),
    "cmos_nor_2": (
        "2-Input CMOS NOR Topology",
        "Series PMOS pull-up network and parallel NMOS pull-down network for Y = (A + B)'.",
    ),
    "processor_memory_bus": (
        "Processor–Memory Bus Architecture",
        "Conceptual address, data, and control bus separation.",
    ),
    "cortex_m_interrupt_flow": (
        "ARM Cortex-M Interrupt Flow",
        "Hardware stacking, vector fetch, ISR execution, and EXC_RETURN unstacking.",
    ),
    "binary_recursion_tree": (
        "Binary Recursion Call Tree",
        "Recursive branching structure for divide-and-conquer recurrence analysis.",
    ),
}

_DETERMINISTIC_TRUTH_TABLES: Dict[str, Tuple[str, List[str], List[List[str]]]] = {
    "cmos_inverter": (
        "CMOS Inverter Switching Truth Table",
        ["Input A", "PMOS", "NMOS", "Output Y"],
        [
            ["0", "ON", "OFF", "1 (VDD)"],
            ["1", "OFF", "ON", "0 (GND)"],
        ],
    ),
    "cmos_nand_2": (
        "2-Input CMOS NAND Truth Table",
        ["A", "B", "PMOS Pull-Up (Parallel)", "NMOS Pull-Down (Series)", "Y = (A·B)'"],
        [
            ["0", "0", "Both ON", "Both OFF", "1"],
            ["0", "1", "P_A ON, P_B OFF", "N_A OFF, N_B ON", "1"],
            ["1", "0", "P_A OFF, P_B ON", "N_A ON, N_B OFF", "1"],
            ["1", "1", "Both OFF", "Both ON", "0"],
        ],
    ),
    "cmos_nor_2": (
        "2-Input CMOS NOR Truth Table",
        ["A", "B", "PMOS Pull-Up (Series)", "NMOS Pull-Down (Parallel)", "Y = (A+B)'"],
        [
            ["0", "0", "Both ON", "Both OFF", "1"],
            ["0", "1", "P_A ON, P_B OFF", "N_A OFF, N_B ON", "0"],
            ["1", "0", "P_A OFF, P_B ON", "N_A ON, N_B OFF", "0"],
            ["1", "1", "Both OFF", "Both ON", "0"],
        ],
    ),
}


def assemble_topic_explanation(
    compact: CompactExplanationAI,
    *,
    title: str,
    mode: str,
    approach_used: Optional[str] = None,
) -> TopicExplanationResponse:
    resolved_approach = approach_used or (
        "Alternative intuition-first explanation"
        if mode == "alternative"
        else f"Direct {mode} explanation"
    )
    return TopicExplanationResponse(
        title=title[:200],
        mode=mode,
        overview=compact.overview,
        sections=[
            ExplanationSection(heading=s.heading, content=s.content)
            for s in compact.sections
        ],
        examples=[
            ExplanationExample(type=e.type, title=e.title, description=e.description)
            for e in compact.examples
        ],
        key_points=list(compact.key_points),
        approach_used=resolved_approach,
    )


def assemble_structured_note(
    compact: CompactNoteAI,
    *,
    title: str,
    subtitle: str,
    note_type: str,
) -> StructuredNoteContent:
    return StructuredNoteContent(
        title=title[:200],
        subtitle=subtitle[:200],
        note_type=note_type,
        summary=compact.summary,
        sections=[
            NoteSection(
                heading=s.heading,
                content=s.content,
                subsections=[],
            )
            for s in compact.sections
        ],
        definitions=[
            NoteDefinitionItem(
                term=d.term,
                definition=d.definition,
                context_or_example=None,
            )
            for d in compact.definitions
        ],
        formulas=[
            NoteFormulaItem(
                name=f.name,
                formula=f.formula,
                variable_definitions=list(f.variables),
                units_or_notes=f.conditions or None,
            )
            for f in compact.formulas
        ],
        qa_pairs=[
            NoteQAItem(
                question=q.question,
                answer=q.answer,
                marks_weight=q.marks if q.marks and q.marks.strip() not in ("", "}, {", "{", "}") else None,
            )
            for q in compact.qa_pairs
        ],
        key_takeaways=list(compact.key_takeaways),
        custom_notes_metadata=None,
    )


def assemble_visual_revision(
    compact: CompactVisualRevisionAI,
    *,
    title: str,
    subtitle: str,
    visual_format: str,
    detail_level: str,
) -> VisualRevisionContent:
    blocks: List[VisualBlock] = []
    blk_idx = 1

    def next_id() -> str:
        nonlocal blk_idx
        bid = f"blk-{blk_idx}"
        blk_idx += 1
        return bid

    seen_primitives: set[str] = set()
    for pid in compact.verified_primitives:
        clean_pid = (pid or "").strip()
        if clean_pid in _VERIFIED_PRIMITIVE_INFO and clean_pid not in seen_primitives:
            seen_primitives.add(clean_pid)
            p_title, p_caption = _VERIFIED_PRIMITIVE_INFO[clean_pid]
            blocks.append(
                VerifiedDiagramBlock(
                    id=next_id(),
                    primitive_id=clean_pid,  # type: ignore[arg-type]
                    title=p_title,
                    caption=p_caption,
                    layout_hint="full",
                )
            )
            if clean_pid in _DETERMINISTIC_TRUTH_TABLES:
                tt_title, tt_headers, tt_rows = _DETERMINISTIC_TRUTH_TABLES[clean_pid]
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

    for d in compact.definitions:
        blocks.append(
            DefinitionBlock(
                id=next_id(),
                term=d.term[:120],
                definition=d.definition[:600],
                layout_hint="half",
            )
        )

    for f in compact.formulas:
        blocks.append(
            FormulaBlock(
                id=next_id(),
                title=f.title[:120],
                expression=f.expression[:500],
                assumptions=[f.conditions[:200]] if f.conditions else [],
                applicability=f.conditions[:240] if f.conditions else None,
                example=f.example[:300] if f.example else None,
                layout_hint="half",
            )
        )

    for ex in compact.worked_examples:
        blocks.append(
            WorkedExampleBlock(
                id=next_id(),
                title=ex.title[:140],
                problem_statement=ex.problem[:500],
                given=[],
                required=ex.title[:200],
                method="Step-by-step derivation",
                steps=[
                    WorkedStep(description=step[:300])
                    for step in ex.steps
                ],
                final_answer=ex.final_answer[:300],
                layout_hint="full",
            )
        )

    if compact.exam_tips:
        blocks.append(
            ExamTipBlock(
                id=next_id(),
                title="Exam Tips & Common Pitfalls",
                tips=[t[:300] for t in compact.exam_tips],
                layout_hint="full",
            )
        )

    if not blocks:
        blocks.append(
            ExamTipBlock(
                id=next_id(),
                title="Key Summary",
                tips=[compact.learning_objective[:300]],
                layout_hint="full",
            )
        )

    return VisualRevisionContent(
        schema_version="1.0",
        title=title[:140],
        subtitle=subtitle[:200],
        visual_format=visual_format,  # type: ignore[arg-type]
        detail_level=detail_level,  # type: ignore[arg-type]
        learning_objective=compact.learning_objective[:300],
        pages=[
            VisualRevisionPage(
                page_number=1,
                page_title=title[:120],
                layout_mode="infographic_grid",
                blocks=blocks,
            )
        ],
    )
