"""Isolated Live Compact-Schema Acceptance Harness (Max 4 Groq Calls, AI_MAX_RETRIES=0).

Executes V-01..V-04 using CompactExplanationAI, CompactNoteAI, and CompactVisualRevisionAI,
validates both the compact AI response and the deterministically assembled canonical schema,
and preserves full AIOperation / AIProviderCall accounting in PostgreSQL.
"""

import asyncio
import json
import os
import pathlib
import sys
import time
import uuid

from sqlmodel import Session, select

# Load Supabase runtime config & SSL cert from environment or standard local paths
os.environ.setdefault("ACADEX_ENV_FILE", r"C:\Users\SAMMYAG\.acadex\render_only.env")
os.environ.setdefault("DATABASE_SSL_ROOT_CERT", r"C:\Users\SAMMYAG\.acadex\prod-ca-2021.crt")

BACKEND_DIR = pathlib.Path(__file__).resolve().parents[3] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

groq_key = os.environ.get("GROQ_API_KEY", "").strip()
if not groq_key:
    root_env = BACKEND_DIR.parent / ".env"
    if root_env.exists():
        for ln in root_env.read_text(encoding="utf-8").splitlines():
            if ln.startswith("GROQ_API_KEY="):
                groq_key = ln.split("=", 1)[1].strip()
                break
assert len(groq_key) > 10, "Missing GROQ_API_KEY"

from app.core.config import settings
from app.core.database import engine
from app.models.ai_usage import AIProviderCall
from app.prompts.explain_topic import EXPLAIN_TOPIC_SYSTEM_PROMPT
from app.prompts.generate_note import GENERATE_NOTE_SYSTEM_PROMPT
from app.schemas.compact_ai import CompactExplanationAI, CompactNoteAI, CompactVisualRevisionAI
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.quota_manager import AIQuotaManager
from app.services.ai.types import (
    AcademicDomain,
    AIOperationContext,
    EducationalTaskCategory,
    PrivacyClassification,
)
from app.services.compact_assembly import (
    assemble_structured_note,
    assemble_topic_explanation,
    assemble_visual_revision,
)
from app.services.visual_revision_prompts import build_compact_visual_revision_system_prompt
from app.services.visual_revision_renderer import render_visual_revision_html
from app.services.visual_revision_validator import validate_visual_revision_content

# Isolated in-memory harness settings (does NOT modify DB HostedRuntimeConfig)
settings.DEPLOYMENT_MODE = "personal_local"
settings.AI_MODE = "restricted_dev_live"
settings.AI_AUTHORIZATION_TIER = "restricted_dev"
settings.AI_OPERATING_PROFILE = "restricted_dev_live"
settings.AI_FREE_ONLY = True
settings.AI_MAX_RETRIES = 0
settings.GEMINI_ENABLED = False
settings.OPENROUTER_ENABLED = False
settings.CLOUDFLARE_ENABLED = False
settings.GROQ_ENABLED = True
settings.GROQ_API_KEY = groq_key

CARDS_PATH = BACKEND_DIR / "app" / "data" / "curated_knowledge_cards.json"
CARDS = {c["concept_id"]: c for c in json.loads(CARDS_PATH.read_text(encoding="utf-8"))["cards"]}
OUT_PATH = pathlib.Path(__file__).resolve().parent / "live_compact_results.json"
MAX_CALLS = 4


def _format_card(card_id: str) -> str:
    c = CARDS[card_id]
    return (
        f"[SOURCE K-{card_id} | Version {c['version']} | Refs: {'; '.join(c['sources'])}]\n"
        f"Core Facts:\n- " + "\n- ".join(c["core_facts"]) + "\n"
        f"Equations & Conditions:\n" + "\n".join(f"- {e['equation']} (Conditions: {e['conditions']})" for e in c["equations_and_applicability"]) + "\n"
        f"Working Principle: {c['working_principle_or_algorithm']}\n"
        f"Worked Example: {c['worked_example']}\n"
        f"Common Misconceptions:\n- " + "\n- ".join(c["common_misconceptions"])
    )


def _wait_for_rolling_tpm(session: Session, model_id: str, est_tokens: int) -> None:
    while True:
        ok, msg = AIQuotaManager.check_provider_quota(session, "groq", model_id, estimated_tokens=est_tokens)
        if ok:
            return
        print(f"TPM_ADMISSION_WAIT ({model_id}, est={est_tokens}): {msg} -> sleeping 12s")
        time.sleep(12)


async def _run_case(session: Session, case: dict) -> dict:
    # Match AIExecutionController's conservative reservation estimate (~output_budget + input_chars/2 + 600)
    est_tokens = case["output_budget"] + (len(case["system_prompt"]) + len(case["user_prompt"])) // 2 + 1200
    _wait_for_rolling_tpm(session, case["model"], est_tokens)

    op_id = f"live-v-{case['id'].lower()}-{uuid.uuid4().hex[:6]}"
    ctx = AIOperationContext(
        operation_id=op_id,
        student_id=None,
        task=case["task"],
        academic_domain=case["domain"],
        preferred_provider="groq",
        preferred_model=case["model"],
        output_token_budget=case["output_budget"],
        max_retries=0,
        bypass_qualification_check=True,
        source_consent_granted=True,
        privacy_classification=PrivacyClassification.GENERAL_PUBLIC_ACADEMIC,
    )
    t0 = time.perf_counter()
    try:
        compact_obj, meta = await AIExecutionController.execute_structured(
            context=ctx,
            system_prompt=case["system_prompt"],
            user_prompt=case["user_prompt"],
            response_schema=case["schema"],
            session=session,
        )
        lat_ms = round((time.perf_counter() - t0) * 1000, 1)
        call_row = session.exec(select(AIProviderCall).where(AIProviderCall.operation_id == op_id)).first()
        raw_usage = (meta.usage.raw_usage if meta and meta.usage else {}) or {}

        # Assemble canonical schema deterministically and validate
        canonical = case["assembler"](compact_obj)
        canonical_valid = True
        extra_validation = None
        if case["id"] == "V-04":
            v_status, _v_rep = validate_visual_revision_content(canonical, expected_scope_text="CMOS VLSI Design 2-input CMOS NAND")
            html_out = render_visual_revision_html(canonical)
            extra_validation = {"visual_status": v_status, "rendered_html_chars": len(html_out)}

        return {
            "id": case["id"],
            "model": case["model"],
            "task": case["task"].value,
            "compact_schema": case["schema"].__name__,
            "structured_mode": raw_usage.get("structured_mode", "unknown"),
            "status": "success",
            "canonical_valid": canonical_valid,
            "extra_validation": extra_validation,
            "e2e_latency_ms": lat_ms,
            "provider_latency_ms": round(call_row.latency_ms, 1) if call_row else None,
            "input_tokens": call_row.input_tokens if call_row else None,
            "output_tokens": call_row.output_tokens if call_row else None,
            "reasoning_tokens": raw_usage.get("reasoning_tokens") or (raw_usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            "total_tokens": call_row.total_tokens if call_row else None,
            "compact_output": compact_obj.model_dump(),
            "canonical_output": canonical.model_dump(),
        }
    except Exception as exc:
        lat_ms = round((time.perf_counter() - t0) * 1000, 1)
        call_row = session.exec(select(AIProviderCall).where(AIProviderCall.operation_id == op_id)).first()
        return {
            "id": case["id"],
            "model": case["model"],
            "task": case["task"].value,
            "compact_schema": case["schema"].__name__,
            "status": "failed",
            "error": f"{type(exc).__name__}: {str(exc)[:600]}",
            "e2e_latency_ms": lat_ms,
            "provider_latency_ms": round(call_row.latency_ms, 1) if call_row else None,
            "input_tokens": call_row.input_tokens if call_row else None,
            "output_tokens": call_row.output_tokens if call_row else None,
            "total_tokens": call_row.total_tokens if call_row else None,
        }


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
            "id": "V-02",
            "model": "openai/gpt-oss-20b",
            "task": EducationalTaskCategory.SIMPLE_EXPLANATION,
            "domain": AcademicDomain.EMBEDDED_SYSTEMS,
            "schema": CompactExplanationAI,
            "output_budget": 2200,
            "system_prompt": EXPLAIN_TOPIC_SYSTEM_PROMPT + grounded_instr + _format_card("arm7_interrupt_handling"),
            "user_prompt": "Explain ARM7TDMI IRQ and FIQ exception entry and return in ARM state. Trace instruction at 0x1000 completing (next instruction 0x1004), what LR_irq saves, why SUBS PC, LR, #4 is used, and how LPC2148 VIC acknowledgment differs between Vectored IRQ and FIQ.",
            "assembler": lambda c: assemble_topic_explanation(c, title="ARM7TDMI IRQ & FIQ Exception Handling", mode="simple"),
        },
        {
            "id": "V-03",
            "model": "qwen/qwen3.8-27b",
            "task": EducationalTaskCategory.NOTES_GENERATION,
            "domain": AcademicDomain.EMBEDDED_SYSTEMS,
            "schema": CompactNoteAI,
            "output_budget": 2800,
            "system_prompt": GENERATE_NOTE_SYSTEM_PROMPT + grounded_instr + _format_card("lpc2148_adc_operation"),
            "user_prompt": "Create exam-oriented notes for the NXP LPC2148 10-bit SAR ADC: analog channels on ADC0/ADC1, ADCCLK <= 4.5 MHz formula, conversion clocks, AD0CR/AD0GDR register fields (including exact RESULT bit positions), VIC interrupt channel numbers, and ideal quantization vs approximate voltage conversion.",
            "assembler": lambda c: assemble_structured_note(c, title="NXP LPC2148 10-bit SAR ADC", subtitle="Embedded Systems — Exam Notes", note_type="exam_oriented"),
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

    # Clear restricted_domains in-memory ONLY inside this isolated harness
    for m in ModelRegistry.list_models():
        if m.provider_id == "groq":
            m.restricted_domains = []

    # Preserve already-executed external calls (V-01, V-04) so total external Groq calls never exceed 4
    prior_by_id = {}
    if OUT_PATH.exists():
        for item in json.loads(OUT_PATH.read_text(encoding="utf-8")).get("results", []):
            if item["id"] in {"V-01", "V-04"}:
                prior_by_id[item["id"]] = item

    results_by_id = dict(prior_by_id)
    external_this_run = 0
    max_remaining = MAX_CALLS - len(prior_by_id)  # 4 - 2 = 2
    with Session(engine) as session:
        for c in cases:
            if c["id"] in results_by_id:
                print(f"{c['id']} -> SKIPPED (already executed externally; preserved)")
                continue
            assert external_this_run < max_remaining
            AIHealthTracker.reset_all()
            res = await _run_case(session, c)
            external_this_run += 1
            results_by_id[c["id"]] = res
            print(f"{res['id']} [{res['model']}] -> {res['status']} mode={res.get('structured_mode')} tot={res.get('total_tokens')} lat={res.get('e2e_latency_ms')}ms")

    ordered = [results_by_id[cid] for cid in ("V-01", "V-02", "V-03", "V-04") if cid in results_by_id]
    total_external = len(prior_by_id) + external_this_run
    OUT_PATH.write_text(json.dumps({"calls_executed": total_external, "results": ordered}, indent=2), encoding="utf-8")
    print(f"LIVE_COMPACT_COMPLETE calls={total_external} this_run={external_this_run} saved={OUT_PATH}")


if __name__ == "__main__":
    asyncio.run(main())
