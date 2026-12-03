"""Standardized AI error hierarchy with strict credential and token sanitization.
"""

import re
from typing import Optional


def sanitize_sensitive_data(message: str) -> str:
    """Redacts potential API keys, auth headers, and bearer tokens from error messages."""
    if not message:
        return ""
    # Redact Bearer tokens
    sanitized = re.sub(r"(Bearer\s+)[A-Za-z0-9_\-\.]{8,}", r"\1[REDACTED]", message, flags=re.IGNORECASE)
    # Redact common key query parameters or assignments (e.g. key=AIza..., api_key=gsk_...)
    sanitized = re.sub(r"(api[_-]?key|token|secret|authorization)\s*[:=]\s*['\"]?[A-Za-z0-9_\-\.]{8,}['\"]?", r"\1=[REDACTED]", sanitized, flags=re.IGNORECASE)
    # Redact Google/Groq/OpenRouter typical key formats
    sanitized = re.sub(r"AIza[0-9A-Za-z\-_]{35}", "[REDACTED_GEMINI_KEY]", sanitized)
    sanitized = re.sub(r"gsk_[0-9A-Za-z]{40,}", "[REDACTED_GROQ_KEY]", sanitized)
    sanitized = re.sub(r"sk-or-v1-[0-9a-f]{64}", "[REDACTED_OPENROUTER_KEY]", sanitized)
    return sanitized


class AIError(Exception):
    """Base exception for all AI provider and routing operations."""
    def __init__(self, message: str, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        clean_msg = sanitize_sensitive_data(message)
        super().__init__(clean_msg)
        self.message = clean_msg
        self.provider_id = provider_id
        self.model_id = model_id


class ProviderNotConfiguredError(AIError):
    """Raised when an operation requests a provider whose credentials or settings are missing."""
    pass


class InvalidCredentialsError(AIError):
    """Raised when provider returns HTTP 401/403 or invalid authentication token."""
    pass


class UnsupportedModelError(AIError):
    """Raised when a requested model identifier is unrecognized or unsupported by the provider."""
    pass


class UnsupportedCapabilityError(AIError):
    """Raised when a requested capability (e.g., native JSON schema) is not supported by the model."""
    pass


class AITimeoutError(AIError):
    """Raised when an external AI provider call exceeds the configured request timeout."""
    pass


class AINetworkError(AIError):
    """Raised when DNS, TCP connection, or transport-level network errors occur."""
    pass


class ProviderUnavailableError(AIError):
    """Raised when the provider service is offline or returning HTTP 500/502/503/504."""
    pass


class AIRateLimitError(AIError):
    """Raised when HTTP 429 Too Many Requests or provider quota limit is exceeded."""
    def __init__(self, message: str, retry_after_seconds: Optional[float] = None, provider_id: Optional[str] = None, model_id: Optional[str] = None):
        super().__init__(message, provider_id=provider_id, model_id=model_id)
        self.retry_after_seconds = retry_after_seconds


class InvalidStructuredOutputError(AIError):
    """Raised when provider output fails JSON parsing or Pydantic validation."""
    def __init__(
        self,
        message: str,
        raw_output: Optional[str] = None,
        provider_id: Optional[str] = None,
        model_id: Optional[str] = None,
        usage: Optional[object] = None,
        finish_reason: Optional[str] = None,
    ):
        super().__init__(message, provider_id=provider_id, model_id=model_id)
        self.raw_output = sanitize_sensitive_data(raw_output or "")
        self.usage = usage
        self.finish_reason = finish_reason


class ModelNotPermittedError(AIError):
    """Raised when a model is not on the active free-tier allowlist or explicitly permitted set."""
    pass


class FreeTierEligibilityError(AIError):
    """Raised when an unverified or potentially paid model is requested in free-only mode."""
    pass


class EducationalQualificationRequiredError(AIError):
    """Raised when an unevaluated/disqualified model is requested for student-facing educational tasks."""
    pass


class AIUnavailableError(AIError):
    """Raised when no provider or model is permitted or available to satisfy the request."""
    pass
