"""Reusable OpenAI-compatible HTTP provider adapter foundation.

Supports Groq, OpenRouter, Cloudflare Workers AI, and future OpenAI-compatible
providers (e.g., SambaNova, NVIDIA NIM) with unified error normalization,
rate-limit header extraction, structured JSON parsing, and free-tier hooks.
"""

import asyncio
import json
import logging
import re
import time
import uuid
from typing import Any, Dict, Optional, Tuple, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.services.ai.base import BaseAIProvider
from app.services.ai.errors import (
    AIError,
    AINetworkError,
    AIRateLimitError,
    AITimeoutError,
    InvalidCredentialsError,
    InvalidStructuredOutputError,
    ProviderNotConfiguredError,
    ProviderUnavailableError,
)
from app.services.ai.types import AIResponseMetadata, AIUsageMetadata

T = TypeVar("T", bound=BaseModel)
logger = logging.getLogger("studiy.ai.openai_compat")


def _strip_markdown_fences(raw_text: str) -> str:
    """Strips optional ```json ... ``` wrappers if a provider emits fenced JSON."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


class OpenAICompatibleProvider(BaseAIProvider):
    """Base adapter for providers exposing an OpenAI-compatible `/chat/completions` API."""

    provider_id: str = "openai_compatible"
    display_name: str = "OpenAI-Compatible Provider"
    api_base_url: str = ""
    api_key_env_name: str = "API_KEY"
    supports_response_format_json: bool = True
    supports_response_format_json_schema: bool = False

    def supports_strict_json_schema(self, model: Optional[str] = None) -> bool:
        return self.supports_response_format_json_schema

    @staticmethod
    def _to_strict_json_schema(raw_schema: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Converts a Pydantic JSON schema into strict OpenAI/Groq json_schema format (inline $defs, additionalProperties=false)."""
        import copy

        schema = copy.deepcopy(raw_schema)
        defs = schema.pop("$defs", {}) or {}

        def _resolve(node: Any, depth: int = 0, in_properties: bool = False) -> Any:
            if depth > 20:
                return node
            if isinstance(node, list):
                return [_resolve(item, depth + 1, False) for item in node]
            if not isinstance(node, dict):
                return node
            if "$ref" in node and not in_properties:
                ref_name = str(node["$ref"]).split("/")[-1]
                target = copy.deepcopy(defs.get(ref_name, {}))
                return _resolve(target, depth + 1, False)
            out: Dict[str, Any] = {}
            for k, v in node.items():
                if not in_properties and k in ("default", "title"):
                    continue
                out[k] = _resolve(v, depth + 1, in_properties=(not in_properties and k == "properties"))
            if not in_properties and out.get("type") == "object" and "properties" in out:
                out["additionalProperties"] = False
                out["required"] = list(out["properties"].keys())
            return out

        resolved = _resolve(schema)
        txt = json.dumps(resolved)
        if '"oneOf"' in txt or '"additionalProperties": true' in txt:
            return None
        return resolved

    def _get_base_url(self) -> str:
        return self.api_base_url.rstrip("/")

    def _get_headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    def _validate_model_request(self, model_id: str) -> None:
        """Hook for provider-specific free-tier or plan eligibility validation."""
        return None

    def _enrich_usage(
        self,
        usage: AIUsageMetadata,
        model_id: str,
        raw_response: Dict[str, Any],
    ) -> AIUsageMetadata:
        """Hook for provider-specific compute unit accounting (e.g., Cloudflare neurons)."""
        return usage

    @staticmethod
    def extract_rate_limit_headers(headers: Any) -> Dict[str, Any]:
        """Extracts standard rate-limit headers from an HTTP response without exposing secrets."""
        if not headers:
            return {}
        extracted: Dict[str, Any] = {}
        mapping = {
            "x-ratelimit-limit-requests": "limit_requests",
            "x-ratelimit-remaining-requests": "remaining_requests",
            "x-ratelimit-reset-requests": "reset_requests",
            "x-ratelimit-limit-tokens": "limit_tokens",
            "x-ratelimit-remaining-tokens": "remaining_tokens",
            "x-ratelimit-reset-tokens": "reset_tokens",
            "retry-after": "retry_after",
        }
        for hdr_key, out_key in mapping.items():
            val = headers.get(hdr_key)
            if val is not None:
                extracted[out_key] = str(val)
        return extracted

    def _record_headers(self, headers: Any, model_id: str) -> None:
        parsed = self.extract_rate_limit_headers(headers)
        if parsed:
            from app.services.ai.quota_manager import AIQuotaManager
            AIQuotaManager.record_provider_rate_limit_headers(self.provider_id, model_id, parsed)

    def _normalize_http_error(self, exc: Exception, model_id: str) -> AIError:
        if isinstance(exc, httpx.HTTPStatusError):
            status = exc.response.status_code
            text = exc.response.text
            self._record_headers(exc.response.headers, model_id)
            if status in (401, 403):
                return InvalidCredentialsError(
                    f"{self.display_name} authentication/authorization failed (status={status}): {text}",
                    provider_id=self.provider_id,
                    model_id=model_id,
                )
            if status == 429:
                retry_after = exc.response.headers.get("retry-after")
                retry_float = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else None
                return AIRateLimitError(
                    f"{self.display_name} rate limit exceeded: {text}",
                    retry_after_seconds=retry_float,
                    provider_id=self.provider_id,
                    model_id=model_id,
                )
            if status >= 500:
                return ProviderUnavailableError(
                    f"{self.display_name} service unavailable (status={status}): {text}",
                    provider_id=self.provider_id,
                    model_id=model_id,
                )
            return AIError(
                f"{self.display_name} API error (status={status}): {text}",
                provider_id=self.provider_id,
                model_id=model_id,
            )
        if isinstance(exc, (httpx.TimeoutException, asyncio.TimeoutError)):
            return AITimeoutError(
                f"{self.display_name} request timed out",
                provider_id=self.provider_id,
                model_id=model_id,
            )
        if isinstance(exc, httpx.NetworkError):
            return AINetworkError(
                f"{self.display_name} network error: {str(exc)}",
                provider_id=self.provider_id,
                model_id=model_id,
            )
        return AIError(f"{self.display_name} error: {str(exc)}", provider_id=self.provider_id, model_id=model_id)

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Tuple[str, AIResponseMetadata]:
        if not self.is_configured():
            raise ProviderNotConfiguredError(
                f"{self.api_key_env_name} is not configured.",
                provider_id=self.provider_id,
            )

        target_model = model or self.default_model
        self._validate_model_request(target_model)

        corr_id = correlation_id or str(uuid.uuid4())
        timeout_secs = kwargs.get("timeout_seconds", getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 30.0))
        max_retries = kwargs.get("max_retries", getattr(settings, "AI_MAX_RETRIES", 2))

        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": kwargs.get("temperature", 0.3),
        }
        if "max_tokens" in kwargs:
            payload["max_tokens"] = kwargs["max_tokens"]
        if "reasoning_effort" in kwargs:
            payload["reasoning_effort"] = kwargs["reasoning_effort"]

        headers = self._get_headers()
        endpoint = f"{self._get_base_url()}/chat/completions"

        last_error: Optional[AIError] = None
        for attempt in range(max_retries + 1):
            try:
                t0 = time.perf_counter()
                async with httpx.AsyncClient(timeout=timeout_secs) as client:
                    resp = await client.post(endpoint, json=payload, headers=headers)
                    resp.raise_for_status()
                    self._record_headers(resp.headers, target_model)
                    data = resp.json()

                latency_ms = (time.perf_counter() - t0) * 1000
                content = data["choices"][0]["message"]["content"] or ""

                usage_data = dict(data.get("usage", {}) or {})
                usage_data["structured_mode"] = structured_mode
                reasoning_tok = usage_data.get("reasoning_tokens") or (usage_data.get("completion_tokens_details") or {}).get("reasoning_tokens")
                usage = AIUsageMetadata(
                    input_tokens=usage_data.get("prompt_tokens"),
                    output_tokens=usage_data.get("completion_tokens"),
                    reasoning_tokens=reasoning_tok,
                    total_tokens=usage_data.get("total_tokens"),
                    latency_ms=latency_ms,
                    raw_usage=usage_data,
                )
                usage = self._enrich_usage(usage, target_model, data)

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
            except AIError:
                raise
            except Exception as exc:
                normalized = self._normalize_http_error(exc, target_model)
                last_error = normalized
                if isinstance(normalized, (AIRateLimitError, ProviderUnavailableError, AITimeoutError)) and attempt < max_retries:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                raise normalized

        raise last_error or AIError(
            f"{self.display_name} generation failed",
            provider_id=self.provider_id,
            model_id=target_model,
        )

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any,
    ) -> Tuple[T, AIResponseMetadata]:
        if not self.is_configured():
            raise ProviderNotConfiguredError(
                f"{self.api_key_env_name} is not configured.",
                provider_id=self.provider_id,
            )

        target_model = model or self.default_model
        self._validate_model_request(target_model)

        corr_id = correlation_id or str(uuid.uuid4())
        timeout_secs = kwargs.get("timeout_seconds", getattr(settings, "AI_REQUEST_TIMEOUT_SECONDS", 30.0))
        max_retries = kwargs.get("max_retries", getattr(settings, "AI_MAX_RETRIES", 2))

        strict_schema = (
            self._to_strict_json_schema(response_schema.model_json_schema())
            if self.supports_strict_json_schema(target_model)
            else None
        )
        if strict_schema is not None:
            structured_mode = "json_schema_strict"
            augmented_system_prompt = (
                f"{system_prompt}\n\n"
                f"Respond ONLY with valid JSON matching the provided schema. "
                f"Do not include markdown codeblocks, commentary, or text before/after the JSON."
            )
            response_format: Optional[Dict[str, Any]] = {
                "type": "json_schema",
                "json_schema": {
                    "name": response_schema.__name__,
                    "strict": True,
                    "schema": strict_schema,
                },
            }
        else:
            schema_json = json.dumps(response_schema.model_json_schema())
            augmented_system_prompt = (
                f"{system_prompt}\n\n"
                f"IMPORTANT: You MUST respond ONLY with valid JSON conforming strictly to this JSON schema:\n"
                f"{schema_json}\n"
                f"Do not include markdown codeblocks, commentary, or text before/after the JSON."
            )
            if self.supports_response_format_json:
                structured_mode = "json_object"
                response_format = {"type": "json_object"}
            else:
                structured_mode = "prompt_json"
                response_format = None

        payload: Dict[str, Any] = {
            "model": target_model,
            "messages": [
                {"role": "system", "content": augmented_system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": kwargs.get("temperature", 0.2),
        }
        if response_format is not None:
            payload["response_format"] = response_format
        if "max_tokens" in kwargs:
            payload["max_tokens"] = kwargs["max_tokens"]
        if "reasoning_effort" in kwargs:
            payload["reasoning_effort"] = kwargs["reasoning_effort"]

        headers = self._get_headers()
        endpoint = f"{self._get_base_url()}/chat/completions"

        last_error: Optional[AIError] = None
        for attempt in range(max_retries + 1):
            try:
                t0 = time.perf_counter()
                async with httpx.AsyncClient(timeout=timeout_secs) as client:
                    resp = await client.post(endpoint, json=payload, headers=headers)
                    resp.raise_for_status()
                    self._record_headers(resp.headers, target_model)
                    data = resp.json()

                latency_ms = (time.perf_counter() - t0) * 1000
                choice0 = (data.get("choices") or [{}])[0]
                msg_obj = choice0.get("message", {}) or {}
                raw_content = msg_obj.get("content") or "{}"
                reasoning_content = msg_obj.get("reasoning_content") or msg_obj.get("reasoning")
                finish_reason = choice0.get("finish_reason")

                usage_data = dict(data.get("usage", {}) or {})
                usage_data["structured_mode"] = structured_mode
                reasoning_tok = usage_data.get("reasoning_tokens") or (usage_data.get("completion_tokens_details") or {}).get("reasoning_tokens")
                usage = AIUsageMetadata(
                    input_tokens=usage_data.get("prompt_tokens"),
                    output_tokens=usage_data.get("completion_tokens"),
                    reasoning_tokens=reasoning_tok,
                    total_tokens=usage_data.get("total_tokens"),
                    latency_ms=latency_ms,
                    raw_usage=usage_data,
                )
                usage = self._enrich_usage(usage, target_model, data)

                cleaned_content = _strip_markdown_fences(raw_content)
                try:
                    validated = response_schema.model_validate_json(cleaned_content)
                except ValidationError as ve:
                    diag_note = ""
                    if finish_reason == "length":
                        diag_note += " (truncated at max_tokens)"
                    if (not msg_obj.get("content")) and reasoning_content:
                        diag_note += " (empty content; reasoning_content emitted instead)"
                    raise InvalidStructuredOutputError(
                        f"{self.display_name} output validation failed for {response_schema.__name__}{diag_note}: {str(ve)}",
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
            except AIError:
                raise
            except Exception as exc:
                normalized = self._normalize_http_error(exc, target_model)
                last_error = normalized
                if isinstance(normalized, (AIRateLimitError, ProviderUnavailableError, AITimeoutError)) and attempt < max_retries:
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                raise normalized

        raise last_error or AIError(
            f"{self.display_name} structured generation failed",
            provider_id=self.provider_id,
            model_id=target_model,
        )
