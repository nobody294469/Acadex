"""Groq API provider adapter built on OpenAICompatibleProvider.
"""

from typing import Optional

from app.core.config import settings
from app.services.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.services.ai.types import AIProviderID, ProviderCapability

GROQ_API_BASE_URL = "https://api.groq.com/openai/v1"


class GroqProvider(OpenAICompatibleProvider):
    """Provider adapter for Groq Cloud API."""

    provider_id = AIProviderID.GROQ.value
    display_name = "Groq Cloud"
    api_base_url = GROQ_API_BASE_URL
    api_key_env_name = "GROQ_API_KEY"
    supports_response_format_json = True
    supports_response_format_json_schema = True

    _STRICT_JSON_SCHEMA_MODELS = {
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b",
    }

    def __init__(self, api_key: Optional[str] = None, default_model: Optional[str] = None):
        self._explicit_key = api_key is not None
        if api_key is not None:
            self.api_key = api_key.strip()
        else:
            self.api_key = (getattr(settings, "GROQ_API_KEY", None) or "").strip()
        self.default_model = default_model or getattr(settings, "GROQ_MODEL", None) or "openai/gpt-oss-120b"

    def is_configured(self) -> bool:
        if self._explicit_key:
            return bool(self.api_key)
        return bool(self.api_key or (getattr(settings, "GROQ_API_KEY", None) or "").strip())

    def supports_strict_json_schema(self, model: Optional[str] = None) -> bool:
        target = model or self.default_model
        return target in self._STRICT_JSON_SCHEMA_MODELS

    def get_capabilities(self, model: Optional[str] = None) -> ProviderCapability:
        return ProviderCapability(
            supports_structured_json=True,
            supports_native_json_schema=self.supports_strict_json_schema(model),
            supports_streaming=False,
            supports_system_prompt=True,
            max_context_window=131072,
            max_output_tokens=32768,
        )
