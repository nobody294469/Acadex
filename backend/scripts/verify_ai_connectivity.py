"""Opt-in AI Provider Connectivity Verification Script.

Provides a safe, bounded verification tool for checking cloud AI provider connectivity
without sending personal student data, exceeding token limits, or incurring costs.

Requirements:
- Explicit opt-in via CLI flags (--live required for actual network calls, otherwise runs in dry-run mode).
- Strict bounds: 1 request max, <= 150 output tokens.
- Synthetic academic prompt: "Define a CPU interrupt in computer architecture."
- Free-tier verification: refuses to run against models not marked published_free_tier.
"""

import sys
import os
import argparse
import asyncio
import logging
from pathlib import Path
from pydantic import BaseModel, Field

# Ensure backend root is on sys.path
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.services.ai.types import AIProviderID
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.errors import AIError

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("studiy.verify_ai")


class ConnectivityCheckOutput(BaseModel):
    concept: str = Field(description="Name of the concept defined")
    definition: str = Field(description="Brief 1-2 sentence academic definition")
    exam_significance: str = Field(description="Why this is tested in examinations")


SYNTHETIC_TEST_PROMPT = "Define a CPU interrupt in computer architecture in 1-2 concise sentences."
SYNTHETIC_SYSTEM_PROMPT = (
    "You are an academic computer engineering reference. "
    "Respond with high precision and brevity strictly within 100 words."
)


async def run_verification(provider_id: str, model_id: str, live: bool) -> int:
    print("\n" + "=" * 70)
    print("AI STUDY PLATFORM — PROVIDER CONNECTIVITY VERIFIER (PHASE 7.2A)")
    print("=" * 70)
    print(f"Target Provider : {provider_id}")
    print(f"Target Model    : {model_id}")
    print(f"Execution Mode  : {'LIVE NETWORK CALL' if live else 'DRY RUN (No external requests)'}")
    print("-" * 70)

    # 1. Model Registry Check
    model_info = ModelRegistry.get(model_id)
    if not model_info:
        print(f"❌ REJECTED: Model '{model_id}' is not registered in the system model catalogue.")
        return 1

    print(f"✓ Model Registry: Found '{model_info.display_name}'")
    print(f"  - Provider: {model_info.provider_id}")
    print(f"  - Published Free Tier: {model_info.published_free_tier}")
    print(f"  - Structured JSON Supported: {model_info.supports_structured_json}")
    print(f"  - Qualification Status: {model_info.qualification_status.value}")

    if not model_info.published_free_tier:
        print(f"❌ SAFETY VIOLATION: Model '{model_id}' is not verified as a free-tier model. Live check aborted.")
        return 1

    # 2. Provider Check
    provider = ProviderRegistry.get(provider_id)
    if not provider:
        print(f"❌ REJECTED: Provider '{provider_id}' is unrecognized.")
        return 1

    if not provider.is_configured():
        print(f"❌ NOT CONFIGURED: Credentials for provider '{provider_id}' are missing in environment.")
        print(f"  Please configure the corresponding API key in your .env file.")
        return 1

    print(f"✓ Provider Configured: Credentials present for '{provider.display_name}'")

    if not live:
        print("\n[DRY RUN COMPLETE] Pre-flight checks passed successfully.")
        print("To execute a single, strictly bounded live request (max 150 tokens), re-run with --live.")
        print("=" * 70 + "\n")
        return 0

    # 3. Live Request Execution
    print("\nExecuting single bounded live structured request...")
    print(f"Synthetic Prompt: \"{SYNTHETIC_TEST_PROMPT}\"")

    try:
        result, meta = await provider.generate_structured(
            system_prompt=SYNTHETIC_SYSTEM_PROMPT,
            user_prompt=SYNTHETIC_TEST_PROMPT,
            response_schema=ConnectivityCheckOutput,
            model=model_id,
            max_tokens=150,
            timeout_seconds=20.0
        )

        print("\n✓ SUCCESS: Structured response received and validated!")
        print(f"  Concept          : {result.concept}")
        print(f"  Definition       : {result.definition}")
        print(f"  Exam Significance: {result.exam_significance}")
        print(f"  Latency          : {meta.latency_ms:.1f}ms")
        print(f"  Tokens           : In={meta.usage.input_tokens}, Out={meta.usage.output_tokens}, Total={meta.usage.total_tokens}")
        print("=" * 70 + "\n")
        return 0

    except AIError as aie:
        print(f"\n❌ AI PROVIDER ERROR: [{type(aie).__name__}] {aie.message}")
        print("=" * 70 + "\n")
        return 2
    except Exception as exc:
        print(f"\n❌ UNEXPECTED ERROR: {type(exc).__name__}: {str(exc)}")
        print("=" * 70 + "\n")
        return 3


def main():
    parser = argparse.ArgumentParser(description="Opt-in AI provider connectivity verifier.")
    parser.add_argument(
        "--provider",
        choices=["gemini", "groq", "openrouter"],
        default="gemini",
        help="Target provider (default: gemini)"
    )
    parser.add_argument(
        "--model",
        help="Target model identifier (defaults to provider's configured model)"
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Opt-in flag to authorize an actual single remote network call (default: dry-run only)"
    )

    args = parser.parse_args()

    # Resolve default model if omitted
    model = args.model
    if not model:
        if args.provider == "gemini":
            model = getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")
        elif args.provider == "groq":
            model = getattr(settings, "GROQ_MODEL", "llama-3.3-70b-versatile")
        elif args.provider == "openrouter":
            model = getattr(settings, "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")

    exit_code = asyncio.run(run_verification(args.provider, model, args.live))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
