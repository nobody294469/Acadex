"""Google Gemini API provider adapter using the official Google GenAI SDK.
"""

import asyncio
import logging
import time
import uuid
from typing import TypeVar, Type, Optional, Tuple, Any, Dict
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
logger = logging.getLogger("studiy.ai.gemini")


class GeminiProvider(BaseAIProvider):
    """Provider adapter for Google Gemini via the official Google GenAI SDK."""

    provider_id = AIProviderID.GEMINI.value
    display_name = "Google Gemini"

    def __init__(self, api_key: Optional[str] = None, default_model: Optional[str] = None):
        self._explicit_key = api_key is not None
        if api_key is not None:
            self.api_key = api_key.strip()
        else:
            self.api_key = (settings.GEMINI_API_KEY or "").strip()
        self.default_model = default_model or settings.GEMINI_MODEL or "gemini-2.5-flash"
        self._client = None
        if self.api_key:
            from google import genai
            self._client = genai.Client(api_key=self.api_key)

    def is_configured(self) -> bool:
        if self._explicit_key:
            return bool(self.api_key)
        return bool(self.api_key or (settings.GEMINI_API_KEY or "").strip())

    def get_capabilities(self, model: Optional[str] = None) -> ProviderCapability:
        return ProviderCapability(
            supports_structured_json=True,
            supports_native_json_schema=True,
            supports_streaming=False,
            supports_system_prompt=True,
            max_context_window=1048576,
            max_output_tokens=8192,
        )

    def _normalize_error(self, exc: Exception, model_id: str) -> AIError:
        msg = str(exc)
        lower_msg = msg.lower()
        if "api_key" in lower_msg or "unauthenticated" in lower_msg or "401" in msg or "403" in msg or "invalid_argument" in lower_msg and "key" in lower_msg:
            return InvalidCredentialsError(f"Gemini authentication failed: {msg}", provider_id=self.provider_id, model_id=model_id)
        if "429" in msg or "quota" in lower_msg or "resource_exhausted" in lower_msg:
            return AIRateLimitError(f"Gemini rate limit or quota exceeded: {msg}", provider_id=self.provider_id, model_id=model_id)
        if "timeout" in lower_msg or "deadline" in lower_msg:
            return AITimeoutError(f"Gemini request timed out: {msg}", provider_id=self.provider_id, model_id=model_id)
        if "503" in msg or "unavailable" in lower_msg or "500" in msg or "502" in msg or "504" in msg:
            return ProviderUnavailableError(f"Gemini service unavailable: {msg}", provider_id=self.provider_id, model_id=model_id)
        if "connection" in lower_msg or "dns" in lower_msg:
            return AAINetworkError(f"Gemini network connection failed: {msg}", provider_id=self.provider_id, model_id=model_id) if "AAINetworkError" in globals() else AINetworkError(f"Gemini network error: {msg}", provider_id=self.provider_id, model_id=model_id)
        return AIError(f"Gemini error: {msg}", provider_id=self.provider_id, model_id=model_id)

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any
    ) -> Tuple[str, AIResponseMetadata]:
        if not self.is_configured():
            raise ProviderNotConfiguredError("GEMINI_API_KEY is not configured.", provider_id=self.provider_id)

        target_model = model or self.default_model
        corr_id = correlation_id or str(uuid.uuid4())
        timeout_secs = kwargs.get("timeout_seconds", getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 30.0))
        max_retries = kwargs.get("max_retries", getattr(settings, "AI_MAX_RETRIES", 2))

        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=kwargs.get("temperature", 0.3)
        )

        image_parts = kwargs.get("image_parts") or []
        contents_payload: Any = user_prompt
        if image_parts:
            parts = [types.Part.from_text(text=user_prompt)]
            for im in image_parts[:2]:
                data_bytes = im.get("data")
                mime = im.get("mime_type") or "image/png"
                if data_bytes:
                    parts.append(types.Part.from_bytes(data=data_bytes, mime_type=mime))
            if len(parts) > 1:
                contents_payload = parts

        last_error = None
        for attempt in range(max_retries + 1):
            try:
                t0 = time.perf_counter()
                response = await asyncio.wait_for(
                    self._client.aio.models.generate_content(
                        model=target_model,
                        contents=contents_payload,
                        config=config
                    ),
                    timeout=timeout_secs
                )
                latency_ms = (time.perf_counter() - t0) * 1000

                # Extract token usage if available
                usage = AIUsageMetadata(latency_ms=latency_ms)
                if hasattr(response, "usage_metadata") and response.usage_metadata:
                    um = response.usage_metadata
                    usage.input_tokens = getattr(um, "prompt_token_count", None)
                    usage.output_tokens = getattr(um, "candidates_token_count", None)
                    usage.total_tokens = getattr(um, "total_token_count", None)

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
                return response.text or "", metadata
            except asyncio.TimeoutError:
                last_error = AITimeoutError(f"Gemini call timed out after {timeout_secs}s", provider_id=self.provider_id, model_id=target_model)
                if attempt < max_retries:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                raise last_error
            except Exception as e:
                normalized = self._normalize_error(e, target_model)
                last_error = normalized
                if isinstance(normalized, (AIRateLimitError, ProviderUnavailableError)) and attempt < max_retries:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                raise normalized

        raise last_error or AIError("Gemini generation failed", provider_id=self.provider_id, model_id=target_model)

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
            raise ProviderNotConfiguredError("GEMINI_API_KEY is not configured.", provider_id=self.provider_id)

        target_model = model or self.default_model
        corr_id = correlation_id or str(uuid.uuid4())
        timeout_secs = kwargs.get("timeout_seconds", getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 30.0))
        max_retries = kwargs.get("max_retries", getattr(settings, "AI_MAX_RETRIES", 2))

        from google.genai import types

        import json as _json
        max_out = kwargs.get("max_output_tokens") or kwargs.get("max_tokens")
        schema_dict = response_schema.model_json_schema()
        schema_text = _json.dumps(schema_dict)
        config_kwargs: Dict[str, Any] = {
            "system_instruction": system_prompt,
            "response_mime_type": "application/json",
            "temperature": kwargs.get("temperature", 0.2),
        }
        if '"oneOf"' in schema_text or '"discriminator"' in schema_text or '"additionalProperties"' in schema_text:
            # Discriminated union schemas and open Dict/additionalProperties schemas are unsupported
            # by Gemini Developer API constrained decoding; use JSON mode + schema prompt + strict Pydantic validation.
            config_kwargs["system_instruction"] = (
                f"{system_prompt}\n\n"
                f"IMPORTANT: Return ONLY valid JSON conforming strictly to this JSON schema:\n{schema_text}"
            )
        else:
            config_kwargs["response_schema"] = response_schema
        if max_out:
            config_kwargs["max_output_tokens"] = int(max_out)
        config = types.GenerateContentConfig(**config_kwargs)

        image_parts = kwargs.get("image_parts") or []
        contents_payload: Any = user_prompt
        if image_parts:
            parts = [types.Part.from_text(text=user_prompt)]
            for im in image_parts[:2]:
                data_bytes = im.get("data")
                mime = im.get("mime_type") or "image/png"
                if data_bytes:
                    parts.append(types.Part.from_bytes(data=data_bytes, mime_type=mime))
            if len(parts) > 1:
                contents_payload = parts

        last_error = None
        for attempt in range(max_retries + 1):
            try:
                t0 = time.perf_counter()
                response = await asyncio.wait_for(
                    self._client.aio.models.generate_content(
                        model=target_model,
                        contents=contents_payload,
                        config=config
                    ),
                    timeout=timeout_secs
                )
                latency_ms = (time.perf_counter() - t0) * 1000

                # Extract token usage and finish reason BEFORE JSON/schema validation so failed calls retain usage
                usage = AIUsageMetadata(latency_ms=latency_ms)
                if hasattr(response, "usage_metadata") and response.usage_metadata:
                    um = response.usage_metadata
                    usage.input_tokens = getattr(um, "prompt_token_count", None)
                    usage.output_tokens = getattr(um, "candidates_token_count", None)
                    usage.total_tokens = getattr(um, "total_token_count", None)

                finish_reason = None
                try:
                    cands = getattr(response, "candidates", None) or []
                    if cands:
                        fr = getattr(cands[0], "finish_reason", None)
                        finish_reason = str(fr) if fr is not None else None
                except Exception:
                    finish_reason = None

                raw_text = response.text or "{}"
                try:
                    validated = response_schema.model_validate_json(raw_text)
                except ValidationError as ve:
                    trunc_note = " (output truncated at max_output_tokens)" if (finish_reason and "MAX_TOKENS" in finish_reason.upper()) else ""
                    raise InvalidStructuredOutputError(
                        f"Failed to validate Gemini structured output against {response_schema.__name__}{trunc_note}: {str(ve)}",
                        raw_output=raw_text,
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
            except asyncio.TimeoutError:
                last_error = AITimeoutError(f"Gemini call timed out after {timeout_secs}s", provider_id=self.provider_id, model_id=target_model)
                if attempt < max_retries:
                    await asyncio.sleep(1.5 * (attempt + 1))
                    continue
                raise last_error
            except InvalidStructuredOutputError:
                raise
            except Exception as e:
                normalized = self._normalize_error(e, target_model)
                last_error = normalized
                if isinstance(normalized, (AIRateLimitError, ProviderUnavailableError)) and attempt < max_retries:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                raise normalized

        raise last_error or AIError("Gemini structured generation failed", provider_id=self.provider_id, model_id=target_model)
