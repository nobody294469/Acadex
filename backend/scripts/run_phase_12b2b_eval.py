"""Phase 12B.2B — Targeted Academic Evaluation and Provider Compatibility Recovery.

Hard cumulative ceilings across all sections:
- Max 20 actual provider inference requests
- Max 48,000 total input+output tokens
- Max 1,000 Cloudflare neurons
- Max 1 concurrent inference, 0 automatic retries, 0 unauthorized fallback, ₹0
"""

import argparse
import asyncio
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import dotenv_values
from pydantic import BaseModel, Field
from sqlmodel import Session, SQLModel, create_engine, select

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from scripts.run_phase_12b2a_screening import (
    Case1ConceptResponse,
    Case2NumericalResponse,
    Case3StructuredExamResponse,
    CASES as STAGE1_CASES,
)

ARCHIVE_EVAL_DIR = ROOT_DIR / "_local_archive" / "evaluation_results"
EVAL_DB_PATH = ARCHIVE_EVAL_DIR / "phase12b2b_eval.db"
RESULTS_JSON_PATH = ARCHIVE_EVAL_DIR / "phase12b2b_eval_results.json"

MAX_TOTAL_REQUESTS = 20
MAX_TOTAL_TOKENS = 48000
MAX_CF_NEURONS = 1000.0


class DetailedLearnResponse(BaseModel):
    topic_title: str
    core_intuition: str = Field(..., min_length=40)
    key_concepts: List[str] = Field(..., min_length=3)
    comparison_table: List[Dict[str, str]] = Field(..., min_length=2)
    common_pitfalls: List[str] = Field(..., min_length=2)


class DiagramFlowResponse(BaseModel):
    diagram_title: str
    nodes: List[str] = Field(..., min_length=3)
    edges: List[str] = Field(..., min_length=2)
    explanation: str = Field(..., min_length=30)


class NumericalStepResponse(BaseModel):
    formula_used: str = Field(..., min_length=8)
    intermediate_steps: List[str] = Field(..., min_length=2)
    final_numeric_value: float
    unit: str = Field(..., min_length=1)


class ValidationAuditResponse(BaseModel):
    is_valid: bool
    severity: str
    issues_found: List[str] = Field(..., min_length=1)
    suggested_fix: str = Field(..., min_length=15)


async def _dispatch_one(
    session: Session,
    *,
    op_id: str,
    pid: str,
    mid: str,
    task: Any,
    domain: Any,
    system_prompt: str,
    user_prompt: str,
    schema: Optional[type[BaseModel]],
    max_tokens: int,
    timeout_seconds: float,
    extra_kwargs: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    from app.models.ai_usage import AIOperation, AIProviderCall
    from app.services.ai.execution_controller import AIExecutionController
    from app.services.ai.health_tracker import AIHealthTracker
    from app.services.ai.providers.cloudflare_provider import CloudflareProvider
    from app.services.ai.types import AIOperationContext, EducationalRiskLevel, PrivacyClassification

    ctx = AIOperationContext(
        operation_id=op_id,
        student_id=1,
        task=task,
        risk_level=EducationalRiskLevel.MEDIUM,
        output_token_budget=max_tokens,
        max_retries=0,
        max_calls=1,
        max_tokens=max_tokens * 2,
        preferred_provider=pid,
        preferred_model=mid,
        bypass_qualification_check=True,
        academic_domain=domain,
        is_interactive=False,
        privacy_classification=PrivacyClassification.SYNTHETIC_EVALUATION,
    )

    kwargs = dict(extra_kwargs or {})
    kwargs["timeout_seconds"] = timeout_seconds

    parsed_out = None
    text_out = None
    meta = None
    err_str = None
    try:
        if schema is not None:
            parsed_out, meta = await AIExecutionController.execute_structured(
                context=ctx,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=schema,
                session=session,
                **kwargs,
            )
        else:
            text_out, meta = await AIExecutionController.execute_text(
                context=ctx,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                session=session,
                **kwargs,
            )
    except Exception as exc:
        err_str = f"{type(exc).__name__}: {str(exc)}"
        AIHealthTracker.reset_all()

    op_row = session.exec(select(AIOperation).where(AIOperation.operation_id == op_id)).first()
    call_row = session.exec(select(AIProviderCall).where(AIProviderCall.operation_id == op_id)).first()

    dispatched = bool(op_row and op_row.actual_calls_count > 0)
    in_tok = (call_row.input_tokens or 0) if call_row else 0
    out_tok = (call_row.output_tokens or 0) if call_row else 0
    tot_tok = (call_row.total_tokens or (in_tok + out_tok)) if call_row else 0
    reas_tok = (meta.usage.reasoning_tokens or 0) if meta else 0
    neurons = 0.0
    if dispatched and pid == "cloudflare":
        neurons = CloudflareProvider.estimate_neurons(mid, in_tok, out_tok)

    return {
        "op_id": op_id,
        "provider_id": pid,
        "model_id": mid,
        "dispatched": dispatched,
        "succeeded": err_str is None,
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "reasoning_tokens": reas_tok,
        "total_tokens": tot_tok,
        "neurons": neurons,
        "latency_ms": round(call_row.latency_ms, 1) if call_row else 0.0,
        "error": err_str,
        "output": parsed_out.model_dump() if parsed_out is not None else text_out,
    }


async def run_eval(dry_run: bool = False) -> None:
    ARCHIVE_EVAL_DIR.mkdir(parents=True, exist_ok=True)
    if EVAL_DB_PATH.exists():
        EVAL_DB_PATH.unlink()

    env_vals = dotenv_values(ROOT_DIR / ".env")
    for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"):
        if env_vals.get(k):
            os.environ[k] = env_vals[k].strip()

    from app.core.config import settings
    from app.models.student import Student
    from app.services.ai.health_tracker import AIHealthTracker
    from app.services.ai.providers.registry import ProviderRegistry
    from app.services.ai.types import AcademicDomain, EducationalTaskCategory

    settings.AI_MODE = "restricted_dev_live"
    settings.AI_AUTHORIZATION_TIER = "restricted_dev"
    settings.AI_FREE_ONLY = True
    settings.AI_MAX_RETRIES = 0
    settings.GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
    settings.GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
    settings.OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
    settings.CLOUDFLARE_ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    settings.CLOUDFLARE_API_TOKEN = os.environ.get("CLOUDFLARE_API_TOKEN")
    settings.GEMINI_ENABLED = True
    settings.GROQ_ENABLED = True
    settings.OPENROUTER_ENABLED = True
    settings.CLOUDFLARE_ENABLED = True
    settings.HOURLY_GENERATION_LIMIT_PER_STUDENT = 25
    settings.DAILY_GENERATION_LIMIT_PER_STUDENT = MAX_TOTAL_REQUESTS
    settings.DAILY_TOKEN_LIMIT_PER_STUDENT = MAX_TOTAL_TOKENS
    settings.MAX_CONCURRENT_OPS_PER_STUDENT = 1

    ProviderRegistry.initialize_default_providers()
    AIHealthTracker.reset_all()

    eval_engine = create_engine(f"sqlite:///{EVAL_DB_PATH.as_posix()}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(eval_engine)

    with Session(eval_engine) as session:
        session.add(Student(id=1, full_name="Phase 12B.2B Eval", email="bench12b2b@local.invalid", hashed_password="x"))
        session.commit()

        if dry_run:
            print("DRY_RUN_12B2B_OK", {
                "max_requests": MAX_TOTAL_REQUESTS,
                "max_tokens": MAX_TOTAL_TOKENS,
                "max_cf_neurons": MAX_CF_NEURONS,
            })
            return

        results: List[Dict[str, Any]] = []
        dispatched_count = 0
        cum_tokens = 0
        cum_neurons = 0.0

        async def run_guarded(**kw) -> Optional[Dict[str, Any]]:
            nonlocal dispatched_count, cum_tokens, cum_neurons
            if dispatched_count >= MAX_TOTAL_REQUESTS or cum_tokens >= MAX_TOTAL_TOKENS:
                return None
            if kw["pid"] == "cloudflare" and cum_neurons >= MAX_CF_NEURONS:
                return None
            res = await _dispatch_one(session, **kw)
            results.append(res)
            if res["dispatched"]:
                dispatched_count += 1
                cum_tokens += res["total_tokens"]
                cum_neurons += res["neurons"]
            return res

        s1_map = {c["case_id"]: c for c in STAGE1_CASES}

        # --- SECTION A: Groq Deferred Screening (<=4 requests, <=8,000 tokens) ---
        print("[Section A] Groq deferred screening...")
        await run_guarded(
            op_id="p12b2b-A1-gptoss20b-STRUCT",
            pid="groq", mid="openai/gpt-oss-20b",
            task=EducationalTaskCategory.QUESTION_GENERATION,
            domain=AcademicDomain.EMBEDDED_SYSTEMS,
            system_prompt=s1_map["STRUCT-GEN-03"]["system_prompt"],
            user_prompt=s1_map["STRUCT-GEN-03"]["user_prompt"],
            schema=Case3StructuredExamResponse,
            max_tokens=1500, timeout_seconds=45.0,
        )
        # Space Groq requests to stay cleanly inside 8,000 TPM rolling 60s window
        for idx, cid in enumerate(("CONCEPT-ARCH-01", "NUM-ALGO-02", "STRUCT-GEN-03"), start=1):
            await asyncio.sleep(22)
            c = s1_map[cid]
            await run_guarded(
                op_id=f"p12b2b-A{idx+1}-qwen38-{cid}",
                pid="groq", mid="qwen/qwen3.8-27b",
                task=EducationalTaskCategory.QUESTION_GENERATION,
                domain=AcademicDomain.EMBEDDED_SYSTEMS,
                system_prompt=c["system_prompt"],
                user_prompt=c["user_prompt"],
                schema=c["schema"],
                max_tokens=1500, timeout_seconds=45.0,
            )

        # --- SECTION B: Cloudflare Compatibility Diagnosis (<=4 requests, <=1,000 neurons) ---
        print("[Section B] Cloudflare compatibility diagnosis...")
        for mid, short_name, struct_case in [
            ("@cf/google/gemma-4-26b-a4b-it", "gemma4", "CONCEPT-ARCH-01"),
            ("@cf/zai-org/glm-4.7-flash", "glm47", "NUM-ALGO-02"),
        ]:
            await run_guarded(
                op_id=f"p12b2b-B-{short_name}-plaintext",
                pid="cloudflare", mid=mid,
                task=EducationalTaskCategory.SIMPLE_EXPLANATION,
                domain=AcademicDomain.EMBEDDED_SYSTEMS,
                system_prompt="You are an embedded systems professor. Reply in concise plain text.",
                user_prompt="In 4 sentences, explain why I2C requires pull-up resistors on SDA and SCL.",
                schema=None,
                max_tokens=1024, timeout_seconds=60.0,
                extra_kwargs={"reasoning_effort": "low"},
            )
            c = s1_map[struct_case]
            await run_guarded(
                op_id=f"p12b2b-B-{short_name}-struct",
                pid="cloudflare", mid=mid,
                task=EducationalTaskCategory.QUESTION_GENERATION,
                domain=AcademicDomain.ALGORITHMS if struct_case == "NUM-ALGO-02" else AcademicDomain.EMBEDDED_SYSTEMS,
                system_prompt=c["system_prompt"],
                user_prompt=c["user_prompt"],
                schema=c["schema"],
                max_tokens=2048, timeout_seconds=60.0,
                extra_kwargs={"reasoning_effort": "low"},
            )

        # --- SECTION C: Targeted Deeper Academic Evaluation (<=12 requests) ---
        print("[Section C] Targeted deeper academic evaluation...")
        # C1-C4: Gemini 3.5 Flash-Lite
        await run_guarded(
            op_id="p12b2b-C1-gemini-STRUCT",
            pid="gemini", mid="gemini-3.5-flash-lite",
            task=EducationalTaskCategory.QUESTION_GENERATION,
            domain=AcademicDomain.EMBEDDED_SYSTEMS,
            system_prompt=s1_map["STRUCT-GEN-03"]["system_prompt"],
            user_prompt=s1_map["STRUCT-GEN-03"]["user_prompt"],
            schema=Case3StructuredExamResponse,
            max_tokens=1500, timeout_seconds=45.0,
        )
        await run_guarded(
            op_id="p12b2b-C2-gemini-LEARN",
            pid="gemini", mid="gemini-3.5-flash-lite",
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
            domain=AcademicDomain.EMBEDDED_SYSTEMS,
            system_prompt="You are an embedded systems professor teaching undergraduates.",
            user_prompt="Explain Direct Memory Access (DMA) vs Interrupt-Driven I/O, including a comparison table and common pitfalls. Do not include unnecessary formulas.",
            schema=DetailedLearnResponse,
            max_tokens=1500, timeout_seconds=45.0,
        )
        await run_guarded(
            op_id="p12b2b-C3-gemini-DIAGRAM",
            pid="gemini", mid="gemini-3.5-flash-lite",
            task=EducationalTaskCategory.VISUAL_REVISION_GENERATION,
            domain=AcademicDomain.EMBEDDED_SYSTEMS,
            system_prompt="Create a clean directed architecture diagram in JSON.",
            user_prompt="Represent the ARM Cortex-M interrupt handling flow (Peripheral IRQ -> NVIC -> Stacking -> ISR -> Tail-Chaining/Unstacking) as nodes and directed edges.",
            schema=DiagramFlowResponse,
            max_tokens=1200, timeout_seconds=45.0,
        )
        await run_guarded(
            op_id="p12b2b-C4-gemini-NUM",
            pid="gemini", mid="gemini-3.5-flash-lite",
            task=EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
            domain=AcademicDomain.EMBEDDED_SYSTEMS,
            system_prompt="Solve accurately with units.",
            user_prompt="A 100 MHz CPU executes 2,000,000 instructions with average CPI = 1.5. Calculate total execution time in milliseconds.",
            schema=NumericalStepResponse,
            max_tokens=1000, timeout_seconds=45.0,
        )

        # Wait 65s before Groq Section C so 8K TPM is completely fresh
        print("Waiting 65s for Groq 8K TPM window reset before Section C...")
        await asyncio.sleep(65)

        # C5-C7: Groq GPT-OSS 120B (non-CMOS)
        await run_guarded(
            op_id="p12b2b-C5-gpt120-ALGO",
            pid="groq", mid="openai/gpt-oss-120b",
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
            domain=AcademicDomain.ALGORITHMS,
            system_prompt="You are an algorithms professor.",
            user_prompt="Explain Dijkstra's edge relaxation invariant and give a 3-vertex weighted directed graph counterexample with a negative edge where Dijkstra fails.",
            schema=DetailedLearnResponse,
            max_tokens=1500, timeout_seconds=45.0,
        )
        await asyncio.sleep(25)
        await run_guarded(
            op_id="p12b2b-C6-gpt120-MATH",
            pid="groq", mid="openai/gpt-oss-120b",
            task=EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
            domain=AcademicDomain.MATHEMATICS,
            system_prompt="Solve accurately.",
            user_prompt="Find the larger eigenvalue of the 2x2 matrix A = [[5, 2], [2, 2]] (hint: trace=7, det=6).",
            schema=NumericalStepResponse,
            max_tokens=1200, timeout_seconds=45.0,
        )
        await asyncio.sleep(25)
        await run_guarded(
            op_id="p12b2b-C7-gpt120-VAL",
            pid="groq", mid="openai/gpt-oss-120b",
            task=EducationalTaskCategory.QUESTION_VALIDATION,
            domain=AcademicDomain.ALGORITHMS,
            system_prompt="Audit this exam question and answer key strictly.",
            user_prompt="Audit: Question='What is the worst-case time complexity of Quicksort?' Answer Key='O(n log n)'. Identify any academic flaw and suggest a fix.",
            schema=ValidationAuditResponse,
            max_tokens=1200, timeout_seconds=45.0,
        )

        # C8-C10: OpenRouter Nemotron 3 Ultra (async-only, max_tokens=2500)
        await run_guarded(
            op_id="p12b2b-C8-nemotron-NUM2",
            pid="openrouter", mid="nvidia/nemotron-3-ultra-550b-a55b:free",
            task=EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
            domain=AcademicDomain.ALGORITHMS,
            system_prompt=s1_map["NUM-ALGO-02"]["system_prompt"],
            user_prompt=s1_map["NUM-ALGO-02"]["user_prompt"],
            schema=Case2NumericalResponse,
            max_tokens=2500, timeout_seconds=90.0,
        )
        await run_guarded(
            op_id="p12b2b-C9-nemotron-OS",
            pid="openrouter", mid="nvidia/nemotron-3-ultra-550b-a55b:free",
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
            domain=AcademicDomain.OPERATING_SYSTEMS,
            system_prompt="You are an OS professor.",
            user_prompt="Explain TLB + 2-level page table address translation, including a hit vs miss comparison table and common pitfalls.",
            schema=DetailedLearnResponse,
            max_tokens=2500, timeout_seconds=90.0,
        )
        await run_guarded(
            op_id="p12b2b-C10-nemotron-VAL",
            pid="openrouter", mid="nvidia/nemotron-3-ultra-550b-a55b:free",
            task=EducationalTaskCategory.QUESTION_VALIDATION,
            domain=AcademicDomain.EMBEDDED_SYSTEMS,
            system_prompt="Audit this exam question strictly.",
            user_prompt="Audit: Question='In a 2-input CMOS NOR gate, are the PMOS transistors in parallel?' Answer Key='Yes, PMOS are in parallel and NMOS are in series.' Identify the flaw.",
            schema=ValidationAuditResponse,
            max_tokens=2500, timeout_seconds=90.0,
        )

        # C11-C12: Qwen 3.8 27B (if Section A Qwen passed at least 2/3)
        qwen_a_ok = sum(1 for r in results if r["model_id"] == "qwen/qwen3.8-27b" and r["succeeded"])
        if qwen_a_ok >= 2:
            await asyncio.sleep(30)
            await run_guarded(
                op_id="p12b2b-C11-qwen38-RTOS",
                pid="groq", mid="qwen/qwen3.8-27b",
                task=EducationalTaskCategory.DETAILED_EXPLANATION,
                domain=AcademicDomain.EMBEDDED_SYSTEMS,
                system_prompt="You are an embedded systems professor.",
                user_prompt="Explain unbounded priority inversion in an RTOS and how Priority Inheritance solves it, with a task-timeline table.",
                schema=DetailedLearnResponse,
                max_tokens=1500, timeout_seconds=45.0,
            )
            await asyncio.sleep(30)
            await run_guarded(
                op_id="p12b2b-C12-qwen38-AMAT",
                pid="groq", mid="qwen/qwen3.8-27b",
                task=EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION,
                domain=AcademicDomain.COMPUTER_SCIENCE,
                system_prompt="Solve accurately with units.",
                user_prompt="A cache has hit time 2 ns, miss rate 5%, and miss penalty 40 ns. Compute Average Memory Access Time (AMAT) in ns.",
                schema=NumericalStepResponse,
                max_tokens=1200, timeout_seconds=45.0,
            )

        summary = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "dispatched_requests": dispatched_count,
            "total_tokens": cum_tokens,
            "total_cf_neurons": round(cum_neurons, 2),
            "results": results,
        }
        RESULTS_JSON_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"EVAL_12B2B_DONE dispatched={dispatched_count} tokens={cum_tokens} cf_neurons={cum_neurons:.2f}")
        for r in results:
            print(f"  {r['op_id']} | disp={r['dispatched']} ok={r['succeeded']} tok={r['total_tokens']} n={r['neurons']} lat={r['latency_ms']}ms err={(r['error'] or '')[:80]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_eval(dry_run=args.dry_run))
