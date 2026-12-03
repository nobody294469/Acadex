"""Cloudflare Workers AI provider adapter (OpenAI-compatible `/ai/v1` endpoint).

Disabled by default (`CLOUDFLARE_ENABLED=false`). Enforces Workers Free model
eligibility, blocks Workers Paid-only models when `AI_FREE_ONLY=true`, and
computes conservative Neuron compute-unit estimates distinct from token counts.
"""

from typing import Any, Dict, Optional

import httpx

from app.core.config import settings
from app.services.ai.errors import AIError, FreeTierEligibilityError
from app.services.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.services.ai.types import AIProviderID, AIUsageMetadata, ProviderCapability

CLOUDFLARE_NEURONS_DAILY_FREE_LIMIT = 10000.0
DEFAULT_CONSERVATIVE_NEURONS_PER_1K_INPUT = 25.0
DEFAULT_CONSERVATIVE_NEURONS_PER_1K_OUTPUT = 75.0


class CloudflareProvider(OpenAICompatibleProvider):
    """Provider adapter for Cloudflare Workers AI OpenAI-compatible API."""

    provider_id = AIProviderID.CLOUDFLARE.value
    display_name = "Cloudflare Workers AI"
    api_key_env_name = "CLOUDFLARE_API_TOKEN"
    supports_response_format_json = False

    def __init__(
        self,
        account_id: Optional[str] = None,
        api_token: Optional[str] = None,
        default_model: Optional[str] = None,
    ):
        self._explicit_account = account_id is not None
        self._explicit_key = api_token is not None

        self.account_id = (
            account_id.strip()
            if account_id is not None
            else (getattr(settings, "CLOUDFLARE_ACCOUNT_ID", None) or "").strip()
        )
        self.api_key = (
            api_token.strip()
            if api_token is not None
            else (getattr(settings, "CLOUDFLARE_API_TOKEN", None) or "").strip()
        )
        self.default_model = (
            default_model
            or getattr(settings, "CLOUDFLARE_MODEL", None)
            or "@cf/google/gemma-4-26b-a4b-it"
        )

    def is_configured(self) -> bool:
        acc = self.account_id if self._explicit_account else (
            self.account_id or (getattr(settings, "CLOUDFLARE_ACCOUNT_ID", None) or "").strip()
        )
        tok = self.api_key if self._explicit_key else (
            self.api_key or (getattr(settings, "CLOUDFLARE_API_TOKEN", None) or "").strip()
        )
        return bool(acc and tok)

    def _get_base_url(self) -> str:
        acc = self.account_id or (getattr(settings, "CLOUDFLARE_ACCOUNT_ID", None) or "").strip()
        return f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/v1"

    def get_capabilities(self, model: Optional[str] = None) -> ProviderCapability:
        return ProviderCapability(
            supports_structured_json=True,
            supports_native_json_schema=False,
            supports_streaming=False,
            supports_system_prompt=True,
            max_context_window=131072,
            max_output_tokens=4096,
        )

    def _validate_model_request(self, model_id: str) -> None:
        """Blocks Workers Paid-only or unregistered models when AI_FREE_ONLY is enabled."""
        if not getattr(settings, "AI_FREE_ONLY", True):
            return
        from app.services.ai.model_registry import ModelRegistry

        info = ModelRegistry.get(model_id)
        if not info or info.provider_id != self.provider_id:
            raise FreeTierEligibilityError(
                f"Model '{model_id}' is not registered as a verified Cloudflare Workers Free model.",
                provider_id=self.provider_id,
                model_id=model_id,
            )
        if info.requires_paid_plan or not info.published_free_tier:
            raise FreeTierEligibilityError(
                f"Model '{model_id}' requires the Cloudflare Workers Paid plan and is blocked under AI_FREE_ONLY.",
                provider_id=self.provider_id,
                model_id=model_id,
            )

    def _normalize_http_error(self, exc: Exception, model_id: str) -> AIError:
        if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 403:
            text = exc.response.text or ""
            if "5035" in text or "Workers Paid" in text:
                return FreeTierEligibilityError(
                    f"Cloudflare rejected '{model_id}' because it requires the Workers Paid plan (error 5035).",
                    provider_id=self.provider_id,
                    model_id=model_id,
                )
        return super()._normalize_http_error(exc, model_id)

    @classmethod
    def estimate_neurons(
        cls,
        model_id: str,
        input_tokens: int,
        output_tokens: int,
    ) -> float:
        """Conservatively estimates Cloudflare Neurons from input/output tokens.

        Neurons are GPU compute units distinct from tokens and are tracked separately.
        """
        from app.services.ai.model_registry import ModelRegistry

        info = ModelRegistry.get(model_id)
        in_rate = (
            info.neurons_per_1k_input_tokens
            if info and info.neurons_per_1k_input_tokens is not None
            else DEFAULT_CONSERVATIVE_NEURONS_PER_1K_INPUT
        )
        out_rate = (
            info.neurons_per_1k_output_tokens
            if info and info.neurons_per_1k_output_tokens is not None
            else DEFAULT_CONSERVATIVE_NEURONS_PER_1K_OUTPUT
        )
        in_neurons = (max(0, input_tokens) / 1000.0) * in_rate
        out_neurons = (max(0, output_tokens) / 1000.0) * out_rate
        return round(in_neurons + out_neurons, 2)

    def _enrich_usage(
        self,
        usage: AIUsageMetadata,
        model_id: str,
        raw_response: Dict[str, Any],
    ) -> AIUsageMetadata:
        in_tok = usage.input_tokens or 0
        out_tok = usage.output_tokens or 0
        if in_tok == 0 and out_tok == 0 and usage.total_tokens:
            out_tok = usage.total_tokens
        usage.compute_units = self.estimate_neurons(model_id, in_tok, out_tok)
        usage.compute_unit_name = "neurons"
        return usage
