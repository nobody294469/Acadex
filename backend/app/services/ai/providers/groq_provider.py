"""Groq API provider adapter using async HTTP and structured JSON completions.
"""

import asyncio
import json
import logging
import time
import uuid
from typing import TypeVar, Type, Optional, Tuple, Any, Dict
import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.services.ai.base import BaseAIProvider
from app.services.ai.types import (
    AIProviderID,
    AIResponseMetadata,
    AIUsageMetadata,
    ProviderCapability,
)
from app.services.ai.errors import (
    ProviderNotConfiguredError,
    InvalidCredentialsError,
    AIRateLimitError,
    AITimeoutError,
    ProviderUnavailableError,
    InvalidStructuredOutputError,
    AINetworkError,
    AIError,
)

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger("studiy.ai.groq")
GROQ_API_BASE_URL = "https://api.groq.com/openai/v1"


class GroqProvider(BaseAIProvider):
    """Provider adapter for Groq Cloud API."""

    provider_id = AIProviderID.GROQ.value
    display_name = "Groq Cloud"

    def __init__(self, api_key: Optional[str] = None, default_model: Optional[str] = None):
        self._explicit_key = api_key is not None
        if api_key is not None:
            self.api_key = api_key.strip()
        else:
            self.api_key = (getattr(settings, "GROQ_API_KEY", None) or "").strip()
        self.default_model = default_model or getattr(settings, "GROQ_MODEL", None) or "llama-3.3-70b-versatile"

    def is_configured(self) -> bool:
        if self._explicit_key:
            return bool(self.api_key)
        return bool(self.api_key or (getattr(settings, "GROQ_API_KEY", None) or "").strip())

    def get_capabilities(self, model: Optional[str] = None) -> ProviderCapability:
        return ProviderCapability(
            supports_structured_json=True,
            supports_native_json_schema=False,  # Groq supports json_object response_format
            supports_streaming=False,
            supports_system_prompt=True,
            max_context_window=131072,
            max_output_tokens=32768,
        )

    def _normalize_http_error(self, exc: Exception, model_id: str) -> AIError:
        if isinstance(exc, httpx.HTTPStatusError):
            status = exc.response.status_code
            text = exc.response.text
            if status in (401, 403):
                return InvalidCredentialsError(f"Groq authentication failed (status={status}): {text}", provider_id=self.provider_id, model_id=model_id)
            if status == 429:
                retry_after = exc.response.headers.get("retry-after")
                retry_float = float(retry_after) if retry_after and retry_after.replace(".", "").isdigit() else None
                return AIRateLimitError(f"Groq rate limit exceeded: {text}", retry_after_seconds=retry_float, provider_id=self.provider_id, model_id=model_id)
            if status >= 500:
                return ProviderUnavailableError(f"Groq service unavailable (status={status}): {text}", provider_id=self.provider_id, model_id=model_id)
            return AIError(f"Groq API error (status={status}): {text}", provider_id=self.provider_id, model_id=model_id)
        if isinstance(exc, (httpx.TimeoutException, asyncio.TimeoutError)):
            return AITimeoutError("Groq request timed out", provider_id=self.provider_id, model_id=model_id)
        if isinstance(exc, httpx.NetworkError):
            return AINetworkError(f"Groq network error: {str(exc)}", provider_id=self.provider_id, model_id=model_id)
        return AIError(f"Groq error: {str(exc)}", provider_id=self.provider_id, model_id=model_id)

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any
    ) -> Tuple[str, AIResponseMetadata]:
        if not self.is_configured():
            raise ProviderNotConfiguredError("GROQ_API_KEY is not configured.", provider_id=self.provider_id)

        target_model = model or self.default_model
        corr_id = correlation_id or str(uuid.uuid4())
        timeout_secs = kwargs.get("timeout_seconds", getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 30.0))
        max_retries = kwargs.get("max_retries", getattr(settings, "AI_MAX_RETRIES", 2))

        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": kwargs.get("temperature", 0.3)
        }
        if "max_tokens" in kwargs:
            payload["max_tokens"] = kwargs["max_tokens"]

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        last_error = None
        for attempt in range(max_retries + 1):
            try:
                t0 = time.perf_counter()
                async with httpx.AsyncClient(timeout=timeout_secs) as client:
                    resp = await client.post(
                        f"{GROQ_API_BASE_URL}/chat/completions",
                        json=payload,
                        headers=headers
                    )
                    resp.raise_for_status()
                    data = resp.json()

                latency_ms = (time.perf_counter() - t0) * 1000
                content = data["choices"][0]["message"]["content"] or ""

                usage_data = data.get("usage", {})
                usage = AIUsageMetadata(
                    input_tokens=usage_data.get("prompt_tokens"),
                    output_tokens=usage_data.get("completion_tokens"),
                    total_tokens=usage_data.get("total_tokens"),
                    latency_ms=latency_ms,
                    raw_usage=usage_data
                )

                metadata = AIResponseMetadata(
                    provider_id=self.provider_id,
                    model_id=target_model,
                    execution_mode="live",
                    correlation_id=corr_id,
                    usage=usage,
                    structured_validation_passed=True,
                    latency_ms=latency_ms,
                    retries=attempt,
                    provenance="ai_live",
                )
                return content, metadata
            except Exception as e:
                normalized = self._normalize_http_error(e, target_model)
                last_error = normalized
                if isinstance(normalized, (AIRateLimitError, ProviderUnavailableError, AITimeoutError)) and attempt < max_retries:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                raise normalized

        raise last_error or AIError("Groq generation failed", provider_id=self.provider_id, model_id=target_model)

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any
    ) -> Tuple[T, AIResponseMetadata]:
        if not self.is_configured():
            raise ProviderNotConfiguredError("GROQ_API_KEY is not configured.", provider_id=self.provider_id)

        target_model = model or self.default_model
        corr_id = correlation_id or str(uuid.uuid4())
        timeout_secs = kwargs.get("timeout_seconds", getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 30.0))
        max_retries = kwargs.get("max_retries", getattr(settings, "AI_MAX_RETRIES", 2))

        # Enforce JSON output instruction with the schema structure
        schema_json = json.dumps(response_schema.model_json_schema())
        augmented_system_prompt = (
            f"{system_prompt}\n\n"
            f"IMPORTANT: You MUST respond ONLY with valid JSON conforming strictly to this JSON schema:\n"
            f"{schema_json}\n"
            f"Do not include markdown codeblocks, commentary, or text before/after the JSON."
        )

        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": [
                {"role": "system", "content": augmented_system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": kwargs.get("temperature", 0.2),
            "response_format": {"type": "json_object"}
        }
        if "max_tokens" in kwargs:
            payload["max_tokens"] = kwargs["max_tokens"]

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        last_error = None
        for attempt in range(max_retries + 1):
            try:
                t0 = time.perf_counter()
                async with httpx.AsyncClient(timeout=timeout_secs) as client:
                    resp = await client.post(
                        f"{GROQ_API_BASE_URL}/chat/completions",
                        json=payload,
                        headers=headers
                    )
                    resp.raise_for_status()
                    data = resp.json()

                latency_ms = (time.perf_counter() - t0) * 1000
                choice0 = (data.get("choices") or [{}])[0]
                raw_content = choice0.get("message", {}).get("content") or "{}"
                finish_reason = choice0.get("finish_reason")

                usage_data = data.get("usage", {})
                usage = AIUsageMetadata(
                    input_tokens=usage_data.get("prompt_tokens"),
                    output_tokens=usage_data.get("completion_tokens"),
                    total_tokens=usage_data.get("total_tokens"),
                    latency_ms=latency_ms,
                    raw_usage=usage_data
                )

                try:
                    validated = response_schema.model_validate_json(raw_content)
                except ValidationError as ve:
                    raise InvalidStructuredOutputError(
                        f"Groq output validation failed for {response_schema.__name__}: {str(ve)}",
                        raw_output=raw_content,
                        provider_id=self.provider_id,
                        model_id=target_model,
                        usage=usage,
                        finish_reason=finish_reason,
                    )

                metadata = AIResponseMetadata(
                    provider_id=self.provider_id,
                    model_id=target_model,
                    execution_mode="live",
                    correlation_id=corr_id,
                    usage=usage,
                    structured_validation_passed=True,
                    latency_ms=latency_ms,
                    retries=attempt,
                    provenance="ai_live",
                )
                return validated, metadata
            except InvalidStructuredOutputError:
                raise
            except Exception as e:
                normalized = self._normalize_http_error(e, target_model)
                last_error = normalized
                if isinstance(normalized, (AIRateLimitError, ProviderUnavailableError, AITimeoutError)) and attempt < max_retries:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                raise normalized

        raise last_error or AIError("Groq structured generation failed", provider_id=self.provider_id, model_id=target_model)
