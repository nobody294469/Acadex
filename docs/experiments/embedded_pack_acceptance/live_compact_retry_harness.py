"""Bounded 2-Call Live Retry Harness (V-01 & V-04 only, AI_MAX_RETRIES=0)."""

import asyncio
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from live_compact_acceptance_harness import (
    _format_card,
    _run_case,
    engine,
    AcademicDomain,
    AIHealthTracker,
    CompactExplanationAI,
    CompactVisualRevisionAI,
    EducationalTaskCategory,
    EXPLAIN_TOPIC_SYSTEM_PROMPT,
    ModelRegistry,
    Session,
    assemble_topic_explanation,
    assemble_visual_revision,
    build_compact_visual_revision_system_prompt,
)

OUT_PATH = HERE / "live_compact_retry_results.json"
MAX_CALLS = 2


async def main():
    grounded_instr = (
        "\n\nUse ONLY the provided curated knowledge source(s) below for technical facts, equations, register names, "
        "bit fields, and examples. Cite [K-...] inline. Keep responses concise and well-structured.\n\n"
    )
    cases = [
        {
            "id": "V-01",
            "model": "openai/gpt-oss-120b",
            "task": EducationalTaskCategory.DETAILED_EXPLANATION,
            "domain": AcademicDomain.CMOS_CIRCUITS,
            "schema": CompactExplanationAI,
            "output_budget": 2800,
            "system_prompt": EXPLAIN_TOPIC_SYSTEM_PROMPT + grounded_instr + _format_card("cmos_inverter"),
            "user_prompt": "Explain the static CMOS inverter Voltage Transfer Characteristic (VTC), switching threshold V_M equation, noise margins, and why PMOS/NMOS widths are typically asymmetric.",
            "assembler": lambda c: assemble_topic_explanation(c, title="Static CMOS Inverter", mode="detailed"),
        },
        {
            "id": "V-04",
            "model": "qwen/qwen3.8-27b",
            "task": EducationalTaskCategory.VISUAL_REVISION_GENERATION,
            "domain": AcademicDomain.CMOS_CIRCUITS,
            "schema": CompactVisualRevisionAI,
            "output_budget": 2600,
            "system_prompt": build_compact_visual_revision_system_prompt("formula_sheet", "standard") + grounded_instr + _format_card("cmos_nand_2"),
            "user_prompt": "Generate a concise 1-page Visual Revision sheet for a 2-input CMOS NAND gate using verified primitive 'cmos_nand_2', transistor topology, sizing rule, and common misconceptions.",
            "assembler": lambda c: assemble_visual_revision(c, title="2-Input CMOS NAND Gate", subtitle="CMOS VLSI Design — Formula Sheet", visual_format="formula_sheet", detail_level="standard"),
        },
    ]

    for m in ModelRegistry.list_models():
        if m.provider_id == "groq":
            m.restricted_domains = []

    results = []
    calls_executed = 0
    with Session(engine) as session:
        for c in cases:
            assert calls_executed < MAX_CALLS
            AIHealthTracker.reset_all()
            res = await _run_case(session, c)
            calls_executed += 1
            results.append(res)
            print(f"{res['id']} [{res['model']}] -> {res['status']} mode={res.get('structured_mode')} tot={res.get('total_tokens')} lat={res.get('e2e_latency_ms')}ms")

    OUT_PATH.write_text(json.dumps({"calls_executed": calls_executed, "results": results}, indent=2), encoding="utf-8")
    print(f"RETRY_COMPLETE calls={calls_executed} saved={OUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
