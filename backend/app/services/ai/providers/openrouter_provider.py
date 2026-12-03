"""OpenRouter API provider adapter with strict free-first model enforcement.
"""

from typing import Dict, Optional

from app.core.config import settings
from app.services.ai.errors import FreeTierEligibilityError
from app.services.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.services.ai.types import AIProviderID, ProviderCapability

OPENROUTER_API_BASE_URL = "https://openrouter.ai/api/v1"


class OpenRouterProvider(OpenAICompatibleProvider):
    """Provider adapter for OpenRouter API with free-tier pinning."""

    provider_id = AIProviderID.OPENROUTER.value
    display_name = "OpenRouter"
    api_base_url = OPENROUTER_API_BASE_URL
    api_key_env_name = "OPENROUTER_API_KEY"
    supports_response_format_json = True

    def __init__(self, api_key: Optional[str] = None, default_model: Optional[str] = None):
        self._explicit_key = api_key is not None
        if api_key is not None:
            self.api_key = api_key.strip()
        else:
            self.api_key = (getattr(settings, "OPENROUTER_API_KEY", None) or "").strip()
        self.default_model = default_model or getattr(settings, "OPENROUTER_MODEL", None) or "nvidia/nemotron-3-ultra-550b-a55b:free"

    def is_configured(self) -> bool:
        if self._explicit_key:
            return bool(self.api_key)
        return bool(self.api_key or (getattr(settings, "OPENROUTER_API_KEY", None) or "").strip())

    def get_capabilities(self, model: Optional[str] = None) -> ProviderCapability:
        return ProviderCapability(
            supports_structured_json=True,
            supports_native_json_schema=False,
            supports_streaming=False,
            supports_system_prompt=True,
            max_context_window=131072,
            max_output_tokens=8192,
        )

    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://study-platform.local",
            "X-Title": "AI Study & Exam-Prep Platform",
            "Content-Type": "application/json",
        }

    def _validate_free_tier_model(self, model_id: str) -> None:
        """Enforces that only verified free-tier `:free` endpoints are requested under OpenRouter."""
        free_only = getattr(settings, "AI_FREE_ONLY", True)
        if not free_only:
            return
        if not model_id.endswith(":free"):
            raise FreeTierEligibilityError(
                f"Model '{model_id}' does not carry the verified ':free' suffix. "
                "OpenRouter access is strictly restricted to approved free-tier endpoints.",
                provider_id=self.provider_id,
                model_id=model_id,
            )
        from app.services.ai.model_registry import ModelRegistry

        info = ModelRegistry.get(model_id)
        if info and (info.requires_paid_plan or not info.published_free_tier):
            raise FreeTierEligibilityError(
                f"OpenRouter model '{model_id}' is not free-tier eligible.",
                provider_id=self.provider_id,
                model_id=model_id,
            )

    def _validate_model_request(self, model_id: str) -> None:
        self._validate_free_tier_model(model_id)
