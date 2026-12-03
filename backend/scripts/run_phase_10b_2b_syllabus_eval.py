"""Phase 10B.2B Bounded Live Syllabus Extraction Evaluation Runner.

Enforces strict authorized limits:
- Provider: gemini only
- Model: gemini-3.5-flash-lite only
- Task: SYLLABUS_EXTRACTION only
- Max external requests: 1
- Automatic retries: 0
- Max reserved input tokens: 2,000
- Max output tokens: 2,500
- Cumulative token reservation: 4,500
- No alternative model or provider fallback
- Always restores AI_MODE=mock and AI_AUTHORIZATION_TIER=mock in finally.
"""

import argparse
import asyncio
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.prompts.syllabus_extraction import RESPONSE_SCHEMA, SYSTEM_PROMPT, format_syllabus_prompt
from app.schemas.syllabus import (
    DetectedSubjectSection,
    SupplementarySection,
    SyllabusExtractionResult,
)
from app.services.ai.errors import AIRateLimitError, sanitize_sensitive_data
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.types import (
    AIMode,
    AIOperationContext,
    AcademicDomain,
    EducationalRiskLevel,
    EducationalTaskCategory,
)
from app.services.llm_client import reset_llm_client
from app.services.syllabus_preprocessor import segment_syllabus_document

MAX_REQUESTS = 1
MAX_RETRIES = 0
MAX_INPUT_TOKENS = 2000
MAX_OUTPUT_TOKENS = 2500
CUMULATIVE_TOKEN_BUDGET = 4500
ALLOWED_PROVIDER = "gemini"
ALLOWED_MODEL = "gemini-3.5-flash-lite"


def estimate_input_tokens(system_prompt: str, user_prompt: str) -> int:
    schema_overhead = min(256, len(str(RESPONSE_SCHEMA.model_json_schema())) // 16)
    return (len(system_prompt) + len(user_prompt)) // 3 + 64 + schema_overhead


async def run_bounded_syllabus_eval(
    raw_text: str,
    subject_name: Optional[str] = None,
    page_range: Optional[str] = None,
    live: bool = False,
    student_id: Optional[int] = None,
    session: Optional[Session] = None,
) -> Dict[str, Any]:
    """Runs bounded syllabus extraction via syllabus_preprocessor + AIExecutionController."""
    orig_mode = settings.AI_MODE
    orig_tier = settings.AI_AUTHORIZATION_TIER
    orig_free = settings.AI_FREE_ONLY
    orig_retries = settings.AI_MAX_RETRIES

    seg = segment_syllabus_document(
        raw_text=raw_text,
        subject_hint=subject_name,
        page_range=page_range,
    )
    theory_text = "\n".join(ln for _p, ln in seg.theory_lines).strip() or raw_text.strip()
    user_prompt = format_syllabus_prompt(
        raw_text=theory_text,
        subject_name=seg.subject_name or subject_name,
        course_code=seg.course_code,
    )
    est_in = estimate_input_tokens(SYSTEM_PROMPT, user_prompt)
    if est_in > MAX_INPUT_TOKENS:
        raise AIRateLimitError(
            f"Estimated input tokens ({est_in}) exceed Phase 10B.2B limit ({MAX_INPUT_TOKENS})."
        )
    if (est_in + MAX_OUTPUT_TOKENS) > CUMULATIVE_TOKEN_BUDGET:
        raise AIRateLimitError(
            f"Projected cumulative tokens ({est_in + MAX_OUTPUT_TOKENS}) exceed {CUMULATIVE_TOKEN_BUDGET}."
        )

    report: Dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "live": live,
        "estimated_input_tokens": est_in,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "cumulative_token_budget": CUMULATIVE_TOKEN_BUDGET,
        "max_requests": MAX_REQUESTS,
        "max_retries": MAX_RETRIES,
        "excerpt_sha256": hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
    }

    try:
        if live:
            settings.AI_MODE = "restricted_dev_live"
            settings.AI_AUTHORIZATION_TIER = "restricted_dev"
            settings.AI_FREE_ONLY = True
            settings.AI_MAX_RETRIES = MAX_RETRIES
            exec_mode = AIMode.RESTRICTED_DEV_LIVE.value
            pref_provider: Optional[str] = ALLOWED_PROVIDER
            pref_model: Optional[str] = ALLOWED_MODEL
        else:
            settings.AI_MODE = "mock"
            settings.AI_AUTHORIZATION_TIER = "mock"
            settings.AI_FREE_ONLY = True
            settings.AI_MAX_RETRIES = MAX_RETRIES
            exec_mode = AIMode.MOCK.value
            pref_provider = None
            pref_model = None
        reset_llm_client()

        ctx = AIOperationContext(
            operation_id=str(uuid.uuid4()),
            student_id=student_id,
            subject_name=seg.subject_name or subject_name,
            task=EducationalTaskCategory.SYLLABUS_EXTRACTION,
            academic_domain=AcademicDomain.ALGORITHMS,
            risk_level=EducationalRiskLevel.LOW,
            execution_mode=exec_mode,
            preferred_provider=pref_provider,
            preferred_model=pref_model,
            output_token_budget=MAX_OUTPUT_TOKENS,
            max_calls=MAX_REQUESTS,
            max_tokens=CUMULATIVE_TOKEN_BUDGET,
            max_retries=MAX_RETRIES,
            is_interactive=True,
            required_capabilities=["structured_json"],
        )

        result, meta = await AIExecutionController.execute_structured(
            context=ctx,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_schema=RESPONSE_SCHEMA,
            session=session,
        )

        if not result.subject_name and seg.subject_name:
            result.subject_name = seg.subject_name
        if not result.course_code and seg.course_code:
            result.course_code = seg.course_code
        if not result.teaching_hours and seg.teaching_hours:
            result.teaching_hours = seg.teaching_hours
        if seg.supplementary_sections and not result.supplementary_sections:
            result.supplementary_sections = [
                SupplementarySection.model_validate(s) for s in seg.supplementary_sections
            ]
        if seg.detected_subjects and not result.detected_subjects:
            result.detected_subjects = [
                DetectedSubjectSection.model_validate(d) for d in seg.detected_subjects
            ]
        for w in seg.warnings:
            if w not in result.warnings:
                result.warnings.append(w)
        result.is_mock = not live
        for u_idx, unit in enumerate(result.units):
            unit.order = u_idx + 1
            unit.title = unit.title.strip()
            for t_idx, topic in enumerate(unit.topics):
                topic.order = t_idx + 1
                topic.title = topic.title.strip()

        report["status"] = "completed"
        report["provider"] = meta.provider_id
        report["model"] = meta.model_id
        report["latency_ms"] = meta.latency_ms
        report["usage"] = {
            "input_tokens": meta.usage.input_tokens if meta.usage else None,
            "output_tokens": meta.usage.output_tokens if meta.usage else None,
            "total_tokens": meta.usage.total_tokens if meta.usage else None,
        }
        report["calls_made"] = ctx.calls_made
        report["tokens_consumed"] = ctx.tokens_consumed
        report["extraction"] = result.model_dump()
        return report
    except Exception as exc:
        report["status"] = "failed"
        report["error_type"] = type(exc).__name__
        report["error"] = sanitize_sensitive_data(str(exc))
        return report
    finally:
        settings.AI_MODE = orig_mode
        settings.AI_AUTHORIZATION_TIER = orig_tier
        settings.AI_FREE_ONLY = orig_free
        settings.AI_MAX_RETRIES = orig_retries
        reset_llm_client()


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 10B.2B Bounded Syllabus Extraction Runner")
    parser.add_argument("--input", required=True, help="Path to approved UTF-8 syllabus excerpt text file")
    parser.add_argument("--subject", default="Design and Analysis of Algorithms")
    parser.add_argument("--live", action="store_true", help="Run in restricted_dev_live mode (requires --approved-sha256)")
    parser.add_argument("--approved-sha256", default="", help="SHA-256 of user-approved excerpt")
    parser.add_argument("--out", default="", help="Output JSON path")
    args = parser.parse_args()

    raw_text = Path(args.input).read_text(encoding="utf-8")
    actual_sha = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
    if args.live and args.approved_sha256 != actual_sha:
        raise SystemExit(
            f"Refusing live dispatch: excerpt SHA-256 ({actual_sha}) does not match --approved-sha256 ({args.approved_sha256})."
        )

    with Session(engine) as session:
        res = asyncio.run(
            run_bounded_syllabus_eval(
                raw_text=raw_text,
                subject_name=args.subject,
                live=args.live,
                session=session,
            )
        )
    out_text = json.dumps(res, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(out_text, encoding="utf-8")
    print(f"Status: {res['status']} | Provider: {res.get('provider')} | Model: {res.get('model')} | Usage: {res.get('usage')}")


if __name__ == "__main__":
    main()
