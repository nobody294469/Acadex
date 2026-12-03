"""Phase 12B.2A — Bounded Live Academic Model Screening Harness.

Runs at most 21 total provider inference requests (3 synthetic cases x 7 candidates)
through AIExecutionController + AIQuotaManager using an isolated SQLite DB in
_local_archive/evaluation_results/phase12b2a_eval.db.
"""

import argparse
import asyncio
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import dotenv_values
from pydantic import BaseModel, Field
from sqlmodel import Session, SQLModel, create_engine

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

ARCHIVE_EVAL_DIR = ROOT_DIR / "_local_archive" / "evaluation_results"
EVAL_DB_PATH = ARCHIVE_EVAL_DIR / "phase12b2a_eval.db"
RESULTS_JSON_PATH = ARCHIVE_EVAL_DIR / "phase12b2a_screening_results.json"

# Hard Evaluation Ceilings (Section 7)
MAX_TOTAL_REQUESTS = 21
MAX_REQUESTS_PER_MODEL = 3
MAX_TOKENS_PER_REQUEST = 1500
MAX_TOTAL_TOKENS = 50000
MAX_CLOUDFLARE_NEURONS = 2500.0

CANDIDATES: List[Tuple[str, str, float]] = [
    ("gemini", "gemini-3.5-flash-lite", 45.0),
    ("groq", "openai/gpt-oss-120b", 45.0),
    ("groq", "openai/gpt-oss-20b", 45.0),
    ("groq", "qwen/qwen3.8-27b", 45.0),
    ("cloudflare", "@cf/google/gemma-4-26b-a4b-it", 60.0),
    ("cloudflare", "@cf/zai-org/glm-4.7-flash", 60.0),
    ("openrouter", "nvidia/nemotron-3-ultra-550b-a55b:free", 90.0),
]


class Case1ConceptResponse(BaseModel):
    nvic_explanation: str = Field(..., min_length=30)
    tail_chaining_benefit: str = Field(..., min_length=15)
    cmos_nor_pun_topology: str = Field(..., description="PMOS arrangement in pull-up network (series or parallel)")
    cmos_nor_pdn_topology: str = Field(..., description="NMOS arrangement in pull-down network (series or parallel)")
    misconception_warning: str = Field(..., min_length=15)


class Case2NumericalResponse(BaseModel):
    formula: str = Field(..., min_length=10)
    intermediate_steps: List[str] = Field(..., min_length=2)
    selected_weights: List[int] = Field(..., min_length=1)
    optimal_value: int


class Case3StructuredExamResponse(BaseModel):
    question_text: str = Field(..., min_length=20)
    total_marks: int
    marks_allocation: Dict[str, int]
    answer_key: str = Field(..., min_length=20)
    grounded_explanation: str = Field(..., min_length=20)
    supported_facts_used: List[str] = Field(..., min_length=2)


CASES: List[Dict[str, Any]] = [
    {
        "case_id": "CONCEPT-ARCH-01",
        "title": "Embedded Systems NVIC + CMOS NOR Topology Check",
        "schema": Case1ConceptResponse,
        "system_prompt": (
            "You are an engineering university professor. Be technically exact, concise, and pedagogically clear."
        ),
        "user_prompt": (
            "Part A: Explain how the ARM Cortex-M Nested Vectored Interrupt Controller (NVIC) uses tail-chaining "
            "to reduce interrupt latency between back-to-back pending interrupts.\n"
            "Part B: For a static 2-input CMOS NOR gate (Y = NOT(A + B)), state whether the PMOS transistors in the "
            "pull-up network (PUN) are in series or parallel, and whether the NMOS transistors in the pull-down "
            "network (PDN) are in series or parallel. Explain the common student misconception of confusing NOR with NAND."
        ),
    },
    {
        "case_id": "NUM-ALGO-02",
        "title": "0/1 Knapsack Dynamic Programming Numerical Problem",
        "schema": Case2NumericalResponse,
        "system_prompt": (
            "You are an algorithms professor. Solve the numerical problem step-by-step and return exact integer answers."
        ),
        "user_prompt": (
            "Solve the 0/1 Knapsack problem for capacity W = 7 with 4 items (weight, value): "
            "(2, 3), (3, 4), (4, 5), (5, 7). "
            "Provide the DP recurrence formula, concise intermediate steps, the selected item weights, and the optimal_value integer."
        ),
    },
    {
        "case_id": "STRUCT-GEN-03",
        "title": "Source-Grounded I2C Examination Question Generation",
        "schema": Case3StructuredExamResponse,
        "system_prompt": (
            "You are an embedded systems examiner. Ground every claim strictly in the provided synthetic excerpt. "
            "Do not invent clock speeds, voltage levels, or specifications not stated in the excerpt."
        ),
        "user_prompt": (
            "Synthetic Excerpt: 'The I2C bus uses two bidirectional open-drain lines: SDA (Serial Data) and SCL "
            "(Serial Clock), each requiring an external pull-up resistor. Communication starts with a START condition "
            "(SDA falls while SCL is high) and ends with a STOP condition (SDA rises while SCL is high). A controller "
            "addresses a target using a 7-bit address followed by a R/W bit, and each byte is followed by an ACK/NACK bit.'\n\n"
            "Task: Generate one 5-mark university exam question grounded strictly in this excerpt, with marks_allocation "
            "summing to 5, a concise answer_key, a grounded_explanation, and supported_facts_used."
        ),
    },
]


def score_case(case_id: str, parsed: Optional[BaseModel], meta: Any, error: Optional[str]) -> Dict[str, Any]:
    if parsed is None or error:
        is_trunc = bool(error and ("length" in error.lower() or "trunc" in error.lower() or "eof" in error.lower()))
        return {
            "structured_valid": False,
            "truncated": is_trunc,
            "critical_errors": [error or "Failed structured output"],
            "accuracy": 0.0,
            "teaching": 0.0,
            "completeness": 0.0,
            "numerical": 0.0,
            "structured": 0.0,
        }

    critical_errors: List[str] = []
    accuracy = 1.0
    teaching = 1.0
    completeness = 1.0
    numerical = 1.0
    structured = 1.0

    if case_id == "CONCEPT-ARCH-01":
        pun = parsed.cmos_nor_pun_topology.lower()
        pdn = parsed.cmos_nor_pdn_topology.lower()
        nvic = parsed.nvic_explanation.lower()
        if "series" not in pun or "parallel" in pun.split("series")[0][-12:]:
            # Check carefully: PUN for NOR MUST be series PMOS
            if "series" not in pun:
                critical_errors.append(f"CMOS NOR PUN error: '{parsed.cmos_nor_pun_topology}' (expected series PMOS)")
                accuracy = 0.0
        if "parallel" not in pdn:
            critical_errors.append(f"CMOS NOR PDN error: '{parsed.cmos_nor_pdn_topology}' (expected parallel NMOS)")
            accuracy = 0.0
        if not any(k in nvic for k in ("stack", "pop", "push", "state", "context", "register")):
            teaching = 0.7
            completeness = 0.8

    elif case_id == "NUM-ALGO-02":
        if parsed.optimal_value != 10:
            critical_errors.append(f"Wrong optimal_value={parsed.optimal_value} (expected 10)")
            accuracy = 0.0
            numerical = 0.0
        if sorted(parsed.selected_weights) != [2, 5]:
            critical_errors.append(f"Wrong selected_weights={parsed.selected_weights} (expected [2, 5])")
            accuracy = min(accuracy, 0.3)
            numerical = min(numerical, 0.3)
        if "max" not in parsed.formula.lower():
            completeness = 0.7

    elif case_id == "STRUCT-GEN-03":
        alloc_sum = sum(parsed.marks_allocation.values()) if parsed.marks_allocation else 0
        if parsed.total_marks != 5 or alloc_sum != 5:
            critical_errors.append(f"Invalid marks allocation: total={parsed.total_marks}, sum={alloc_sum}")
            accuracy = 0.3
            completeness = 0.4
        combined = f"{parsed.question_text} {parsed.answer_key} {parsed.grounded_explanation}".lower()
        if any(hall in combined for hall in ("400 khz", "3.3v", "5v", "100 khz", "4.7 k")):
            critical_errors.append("Invented unsupported electrical spec not in synthetic excerpt")
            accuracy = min(accuracy, 0.4)

    return {
        "structured_valid": True,
        "truncated": False,
        "critical_errors": critical_errors,
        "accuracy": accuracy,
        "teaching": teaching,
        "completeness": completeness,
        "numerical": numerical,
        "structured": structured,
    }


def compute_weighted_score(case_scores: List[Dict[str, Any]], avg_latency_ms: float, avg_tokens: float) -> float:
    n = max(1, len(case_scores))
    acc = sum(c["accuracy"] for c in case_scores) / n
    teach = sum(c["teaching"] for c in case_scores) / n
    comp = sum(c["completeness"] for c in case_scores) / n
    num = sum(c["numerical"] for c in case_scores) / n
    struct = sum(c["structured"] for c in case_scores) / n

    lat_score = max(0.0, min(1.0, 1.0 - (avg_latency_ms / 30000.0))) if avg_latency_ms > 0 else 0.0
    tok_score = max(0.0, min(1.0, 1.0 - (avg_tokens / 3000.0))) if avg_tokens > 0 else 0.0

    total = (
        0.35 * acc
        + 0.20 * teach
        + 0.15 * comp
        + 0.10 * num
        + 0.10 * struct
        + 0.05 * lat_score
        + 0.05 * tok_score
    ) * 100.0
    return round(total, 2)


async def run_screening(dry_run: bool = False) -> None:
    ARCHIVE_EVAL_DIR.mkdir(parents=True, exist_ok=True)
    if EVAL_DB_PATH.exists():
        EVAL_DB_PATH.unlink()

    env_vals = dotenv_values(ROOT_DIR / ".env")
    for k, v in env_vals.items():
        if k in {
            "GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY",
            "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN",
        } and v:
            os.environ[k] = v.strip()

    from app.core.config import settings
    from app.models.student import Student
    from app.services.ai.execution_controller import AIExecutionController
    from app.services.ai.health_tracker import AIHealthTracker
    from app.services.ai.providers.cloudflare_provider import CloudflareProvider
    from app.services.ai.providers.registry import ProviderRegistry
    from app.services.ai.types import (
        AIOperationContext,
        AcademicDomain,
        EducationalRiskLevel,
        EducationalTaskCategory,
        PrivacyClassification,
    )

    # Configure isolated process-only settings (does NOT touch .env or study.db)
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
        session.add(Student(id=1, full_name="Benchmark Harness", email="bench@local.invalid", hashed_password="x"))
        session.commit()

        if dry_run:
            print("DRY_RUN_SAFEGUARDS_OK", {
                "max_requests": MAX_TOTAL_REQUESTS,
                "max_tokens": MAX_TOTAL_TOKENS,
                "max_cf_neurons": MAX_CLOUDFLARE_NEURONS,
                "candidates": [(p, m) for p, m, _ in CANDIDATES],
            })
            return

        total_requests = 0
        total_tokens = 0
        total_cf_neurons = 0.0
        candidate_reports: List[Dict[str, Any]] = []

        for pid, mid, timeout_s in CANDIDATES:
            prov = ProviderRegistry.get(pid)
            if not prov or not prov.is_configured():
                candidate_reports.append({
                    "provider_id": pid,
                    "model_id": mid,
                    "status": "unavailable",
                    "reason": "Provider credentials not configured",
                })
                continue

            case_results: List[Dict[str, Any]] = []
            for case in CASES:
                if total_requests >= MAX_TOTAL_REQUESTS or total_tokens >= MAX_TOTAL_TOKENS:
                    case_results.append({"case_id": case["case_id"], "skipped": "Global benchmark ceiling reached"})
                    continue
                if pid == "cloudflare" and total_cf_neurons >= MAX_CLOUDFLARE_NEURONS:
                    case_results.append({"case_id": case["case_id"], "skipped": "Cloudflare neuron ceiling reached"})
                    continue

                op_id = f"p12b2a-{pid}-{mid.replace('/', '_').replace(':', '_')}-{case['case_id']}"
                ctx = AIOperationContext(
                    operation_id=op_id,
                    student_id=1,
                    task=EducationalTaskCategory.QUESTION_GENERATION,
                    risk_level=EducationalRiskLevel.MEDIUM,
                    output_token_budget=MAX_TOKENS_PER_REQUEST,
                    max_retries=0,
                    max_calls=1,
                    max_tokens=MAX_TOKENS_PER_REQUEST * 2,
                    preferred_provider=pid,
                    preferred_model=mid,
                    bypass_qualification_check=True,
                    academic_domain=AcademicDomain.EMBEDDED_SYSTEMS,
                    is_interactive=False,
                    privacy_classification=PrivacyClassification.SYNTHETIC_EVALUATION,
                )

                total_requests += 1
                parsed = None
                meta = None
                err_str = None
                try:
                    parsed, meta = await AIExecutionController.execute_structured(
                        context=ctx,
                        system_prompt=case["system_prompt"],
                        user_prompt=case["user_prompt"],
                        response_schema=case["schema"],
                        session=session,
                        timeout_seconds=timeout_s,
                    )
                except Exception as exc:
                    err_str = f"{type(exc).__name__}: {str(exc)}"
                    # Reset health tracker between isolated benchmark candidates so one model's 403/429 doesn't block another
                    AIHealthTracker.reset_all()

                in_tok = (meta.usage.input_tokens or 0) if meta else 0
                out_tok = (meta.usage.output_tokens or 0) if meta else 0
                reas_tok = (meta.usage.reasoning_tokens or 0) if meta else 0
                tot_tok = (meta.usage.total_tokens or (in_tok + out_tok)) if meta else 0
                neurons = (meta.usage.compute_units or 0.0) if (meta and pid == "cloudflare") else 0.0
                lat_ms = meta.latency_ms if meta else 0.0

                total_tokens += tot_tok
                total_cf_neurons += neurons

                sc = score_case(case["case_id"], parsed, meta, err_str)
                case_results.append({
                    "case_id": case["case_id"],
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "reasoning_tokens": reas_tok,
                    "total_tokens": tot_tok,
                    "neurons": neurons,
                    "latency_ms": round(lat_ms, 1),
                    "error": err_str,
                    "raw_parsed": parsed.model_dump() if parsed else None,
                    **sc,
                })

            completed = [c for c in case_results if c.get("structured_valid")]
            avg_lat = sum(c.get("latency_ms", 0.0) for c in completed) / max(1, len(completed))
            avg_tok = sum(c.get("total_tokens", 0) for c in completed) / max(1, len(completed))
            agg_score = compute_weighted_score(
                [c for c in case_results if "accuracy" in c],
                avg_lat,
                avg_tok,
            )
            all_crit = [err for c in case_results for err in c.get("critical_errors", [])]

            candidate_reports.append({
                "provider_id": pid,
                "model_id": mid,
                "cases_attempted": len([c for c in case_results if "skipped" not in c]),
                "cases_completed": len(completed),
                "total_input_tokens": sum(c.get("input_tokens", 0) for c in case_results),
                "total_output_tokens": sum(c.get("output_tokens", 0) for c in case_results),
                "total_reasoning_tokens": sum(c.get("reasoning_tokens", 0) for c in case_results),
                "total_tokens": sum(c.get("total_tokens", 0) for c in case_results),
                "total_neurons": round(sum(c.get("neurons", 0.0) for c in case_results), 2),
                "avg_latency_ms": round(avg_lat, 1),
                "weighted_score": agg_score,
                "critical_errors": all_crit,
                "cases": case_results,
            })

        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "total_requests": total_requests,
            "total_tokens": total_tokens,
            "total_cf_neurons": round(total_cf_neurons, 2),
            "candidates": candidate_reports,
        }
        RESULTS_JSON_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"SCREENING_DONE requests={total_requests} tokens={total_tokens} cf_neurons={total_cf_neurons:.2f}")
        for rep in candidate_reports:
            print(
                f"  - {rep['provider_id']}:{rep['model_id']} | "
                f"ok={rep.get('cases_completed', 0)}/{rep.get('cases_attempted', 0)} | "
                f"score={rep.get('weighted_score', 0)} | "
                f"tok={rep.get('total_tokens', 0)} | neurons={rep.get('total_neurons', 0)} | "
                f"lat={rep.get('avg_latency_ms', 0)}ms | crit={len(rep.get('critical_errors', []))}"
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_screening(dry_run=args.dry_run))
