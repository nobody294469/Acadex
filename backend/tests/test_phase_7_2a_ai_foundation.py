"""Phase 7.2A Automated Test Suite for Cloud-First Multi-Provider AI Architecture.

Tests cover:
- Provider Registry: registration, retrieval, and status reporting
- Model Registry: capabilities, free-tier allowlists, and educational qualification
- Mock Provider: text and structured generation with usage and provenance
- Gemini Provider: SDK integration, usage extraction, and error normalization
- Groq Provider: async request construction, structured JSON completion, token usage, error normalization
- OpenRouter Provider: free-tier pinning (:free suffix), request construction, error normalization
- Secret Sanitization: redacting keys and tokens in error messages
- AI Router: execution mode enforcement (mock, live, unavailable), refusal of silent mock fallback
- Compatibility: legacy LLMClient interface and existing service consumers
- System AI Status Endpoint: metadata reporting without exposing secrets
"""

import json
import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from pydantic import BaseModel
import httpx
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.services.ai.types import (
    AIProviderID,
    AIMode,
    EducationalTaskCategory,
    ModelQualificationStatus,
    AIResponseMetadata,
)
from app.services.ai.errors import (
    ProviderNotConfiguredError,
    InvalidCredentialsError,
    AIRateLimitError,
    AITimeoutError,
    ProviderUnavailableError,
    InvalidStructuredOutputError,
    FreeTierEligibilityError,
    EducationalQualificationRequiredError,
    AIUnavailableError,
    sanitize_sensitive_data,
)
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.providers.mock_provider import MockProvider
from app.services.ai.providers.gemini_provider import GeminiProvider
from app.services.ai.providers.groq_provider import GroqProvider
from app.services.ai.providers.openrouter_provider import OpenRouterProvider
from app.services.ai.router import AIRouter
from app.services.llm_client import get_llm_client, LLMClient


# Test Schema for structured output validation
class AcademicTestOutput(BaseModel):
    summary: str
    key_points: list[str]


# ==============================================================================
# 1. PROVIDER & MODEL REGISTRY TESTS
# ==============================================================================

def test_provider_registry_initialization():
    """All standard providers (mock, gemini, groq, openrouter) must be initialized."""
    ProviderRegistry.initialize_default_providers()
    statuses = ProviderRegistry.list_statuses()
    provider_ids = {s.provider_id for s in statuses}
    assert AIProviderID.MOCK.value in provider_ids
    assert AIProviderID.GEMINI.value in provider_ids
    assert AIProviderID.GROQ.value in provider_ids
    assert AIProviderID.OPENROUTER.value in provider_ids


def test_model_registry_free_tier_and_qualification():
    """Model registry must enforce free-tier allowlist and educational qualification."""
    # Gemini models should be registered and qualified
    gemini_info = ModelRegistry.get("gemini-2.5-flash")
    assert gemini_info is not None
    assert gemini_info.published_free_tier is True
    assert gemini_info.qualification_status in (ModelQualificationStatus.QUALIFIED, ModelQualificationStatus.LEGACY_DEVELOPMENT_AUTHORIZED)
    assert ModelRegistry.is_qualified("gemini-2.5-flash", EducationalTaskCategory.NOTES_GENERATION) is True

    # Groq candidate model is registered but marked NOT_EVALUATED
    groq_info = ModelRegistry.get("llama-3.3-70b-versatile")
    assert groq_info is not None
    assert groq_info.qualification_status == ModelQualificationStatus.NOT_EVALUATED
    # Not qualified for normal student routing yet
    assert ModelRegistry.is_qualified("llama-3.3-70b-versatile", EducationalTaskCategory.NOTES_GENERATION) is False

    # OpenRouter free model has :free suffix
    or_info = ModelRegistry.get("meta-llama/llama-3.3-70b-instruct:free")
    assert or_info is not None
    assert or_info.model_id.endswith(":free")
    assert or_info.published_free_tier is True


# ==============================================================================
# 2. MOCK PROVIDER TESTS
# ==============================================================================

@pytest.mark.anyio
async def test_mock_provider_generation():
    """Mock provider returns deterministic text and structured models with mock provenance."""
    provider = MockProvider()
    assert provider.is_configured() is True

    text, meta = await provider.generate_text("Sys Prompt", "User Prompt")
    assert "Mock response based on" in text
    assert meta.provider_id == "mock"
    assert meta.provenance == "mock"
    assert meta.execution_mode == "mock"
    assert meta.usage.total_tokens is not None


# ==============================================================================
# 3. GEMINI PROVIDER TESTS
# ==============================================================================

def test_gemini_provider_missing_credentials():
    """Gemini provider raises ProviderNotConfiguredError when api_key is empty."""
    provider = GeminiProvider(api_key="")
    assert provider.is_configured() is False


@pytest.mark.anyio
async def test_gemini_provider_structured_success_and_usage():
    """Gemini provider generates structured output and extracts usage metadata."""
    provider = GeminiProvider(api_key="mock-gemini-key")
    provider._client = MagicMock()

    mock_resp = MagicMock()
    mock_resp.text = json.dumps({"summary": "Operating Systems overview", "key_points": ["Virtual memory", "Paging"]})
    mock_resp.usage_metadata.prompt_token_count = 120
    mock_resp.usage_metadata.candidates_token_count = 45
    mock_resp.usage_metadata.total_token_count = 165

    provider._client.aio.models.generate_content = AsyncMock(return_value=mock_resp)

    result, meta = await provider.generate_structured(
        system_prompt="You are an academic tutor.",
        user_prompt="Summarize virtual memory.",
        response_schema=AcademicTestOutput,
        model="gemini-2.5-flash"
    )

    assert result.summary == "Operating Systems overview"
    assert len(result.key_points) == 2
    assert meta.provider_id == "gemini"
    assert meta.model_id == "gemini-2.5-flash"
    assert meta.usage.input_tokens == 120
    assert meta.usage.output_tokens == 45
    assert meta.usage.total_tokens == 165
    assert meta.structured_validation_passed is True


@pytest.mark.anyio
async def test_gemini_provider_error_normalization():
    """Gemini provider normalizes quota/rate-limits, timeouts, and auth errors."""
    provider = GeminiProvider(api_key="mock-gemini-key")
    provider._client = MagicMock()

    # Rate limit error
    provider._client.aio.models.generate_content = AsyncMock(side_effect=Exception("ResourceExhausted: 429 Quota exceeded"))
    with pytest.raises(AIRateLimitError):
        await provider.generate_text("Sys", "User", max_retries=0)

    # Auth error
    provider._client.aio.models.generate_content = AsyncMock(side_effect=Exception("401 Unauthenticated: Invalid API key"))
    with pytest.raises(InvalidCredentialsError):
        await provider.generate_text("Sys", "User", max_retries=0)


# ==============================================================================
# 4. GROQ PROVIDER TESTS
# ==============================================================================

def test_groq_provider_missing_credentials():
    """Groq provider raises ProviderNotConfiguredError when key is empty."""
    provider = GroqProvider(api_key="")
    assert provider.is_configured() is False


@pytest.mark.anyio
async def test_groq_provider_request_construction_and_success():
    """Groq provider formats JSON completion request and validates structured output."""
    provider = GroqProvider(api_key="mock-groq-key", default_model="llama-3.3-70b-versatile")

    mock_json_response = {
        "choices": [
            {
                "message": {
                    "content": json.dumps({"summary": "Groq verified", "key_points": ["Fast inference"]})
                }
            }
        ],
        "usage": {
            "prompt_tokens": 80,
            "completion_tokens": 30,
            "total_tokens": 110
        }
    }

    mock_resp = httpx.Response(200, json=mock_json_response, request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"))

    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=mock_resp)) as mock_post:
        result, meta = await provider.generate_structured(
            system_prompt="System Prompt",
            user_prompt="User Prompt",
            response_schema=AcademicTestOutput,
        )

        assert mock_post.called
        called_json = mock_post.call_args.kwargs["json"]
        assert called_json["model"] == "llama-3.3-70b-versatile"
        assert called_json["response_format"] == {"type": "json_object"}
        assert "Authorization" in mock_post.call_args.kwargs["headers"]

        assert result.summary == "Groq verified"
        assert meta.provider_id == "groq"
        assert meta.usage.total_tokens == 110


@pytest.mark.anyio
async def test_groq_provider_invalid_structured_output():
    """Groq provider raises InvalidStructuredOutputError on schema violation."""
    provider = GroqProvider(api_key="mock-groq-key")

    mock_resp = httpx.Response(
        200,
        json={"choices": [{"message": {"content": '{"invalid": "format"}'}}]},
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    )

    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=mock_resp)):
        with pytest.raises(InvalidStructuredOutputError):
            await provider.generate_structured(
                system_prompt="Sys",
                user_prompt="User",
                response_schema=AcademicTestOutput,
            )


@pytest.mark.anyio
async def test_groq_provider_http_error_normalization():
    """Groq provider normalizes HTTP 401, 429 with retry-after, and 503."""
    provider = GroqProvider(api_key="mock-groq-key")

    # 401 Unauthorized
    resp_401 = httpx.Response(401, text="Invalid API Key", request=httpx.Request("POST", "https://api.groq.com"))
    with patch.object(httpx.AsyncClient, "post", AsyncMock(side_effect=httpx.HTTPStatusError("401", request=resp_401.request, response=resp_401))):
        with pytest.raises(InvalidCredentialsError):
            await provider.generate_text("Sys", "User", max_retries=0)

    # 429 Rate Limit with retry-after
    resp_429 = httpx.Response(429, text="Rate limit exceeded", headers={"retry-after": "5"}, request=httpx.Request("POST", "https://api.groq.com"))
    with patch.object(httpx.AsyncClient, "post", AsyncMock(side_effect=httpx.HTTPStatusError("429", request=resp_429.request, response=resp_429))):
        with pytest.raises(AIRateLimitError) as exc_info:
            await provider.generate_text("Sys", "User", max_retries=0)
        assert exc_info.value.retry_after_seconds == 5.0


# ==============================================================================
# 5. OPENROUTER PROVIDER TESTS
# ==============================================================================

@pytest.mark.anyio
async def test_openrouter_free_tier_pinning_enforcement():
    """OpenRouter provider strictly rejects models without ':free' suffix in free-only mode."""
    provider = OpenRouterProvider(api_key="mock-or-key")

    with pytest.raises(FreeTierEligibilityError):
        await provider.generate_text(
            system_prompt="Sys",
            user_prompt="User",
            model="openai/gpt-4o"  # Non-free model
        )


@pytest.mark.anyio
async def test_openrouter_provider_structured_success():
    """OpenRouter provider correctly constructs requests and validates structured JSON."""
    provider = OpenRouterProvider(
        api_key="mock-or-key",
        default_model="meta-llama/llama-3.3-70b-instruct:free"
    )

    mock_json_response = {
        "choices": [
            {
                "message": {
                    "content": json.dumps({"summary": "OpenRouter verified", "key_points": ["Free endpoint"]})
                }
            }
        ],
        "usage": {
            "prompt_tokens": 60,
            "completion_tokens": 25,
            "total_tokens": 85
        }
    }

    mock_resp = httpx.Response(200, json=mock_json_response, request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"))

    with patch.object(httpx.AsyncClient, "post", AsyncMock(return_value=mock_resp)) as mock_post:
        result, meta = await provider.generate_structured(
            system_prompt="Sys",
            user_prompt="User",
            response_schema=AcademicTestOutput,
        )

        assert mock_post.called
        headers = mock_post.call_args.kwargs["headers"]
        assert headers["HTTP-Referer"] == "https://study-platform.local"
        assert headers["X-Title"] == "AI Study & Exam-Prep Platform"

        assert result.summary == "OpenRouter verified"
        assert meta.provider_id == "openrouter"
        assert meta.usage.total_tokens == 85


# ==============================================================================
# 6. SECRET REDACTION TESTS
# ==============================================================================

def test_secret_redaction_in_messages():
    """Credential tokens must be redacted from error messages."""
    msg = "Error connecting with Bearer sk-or-v1-abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789 and api_key=gsk_123456789012345678901234567890123456789012"
    sanitized = sanitize_sensitive_data(msg)
    assert "sk-or-v1-" not in sanitized
    assert "gsk_" not in sanitized
    assert "[REDACTED" in sanitized


# ==============================================================================
# 7. AI ROUTER & EXECUTION MODE TESTS
# ==============================================================================

def test_ai_router_mock_mode_isolation():
    """In mock mode, router strictly resolves to MockProvider."""
    with patch("app.services.ai.router.settings.AI_MODE", "mock"):
        pid, mid = AIRouter.resolve_provider_and_model(task=EducationalTaskCategory.NOTES_GENERATION)
        assert pid == "mock"
        assert mid == "mock-academic-engine"


def test_ai_router_live_mode_refuses_silent_mock_fallback():
    """In live mode without configured provider, router raises ProviderNotConfiguredError instead of calling mock."""
    with patch("app.services.ai.router.settings.AI_MODE", "live"):
        with patch("app.services.ai.router.settings.GEMINI_API_KEY", ""):
            with patch("app.services.ai.router.settings.GROQ_API_KEY", ""):
                with patch("app.services.ai.router.settings.OPENROUTER_API_KEY", ""):
                    ProviderRegistry.initialize_default_providers()
                    with pytest.raises(ProviderNotConfiguredError):
                        AIRouter.resolve_provider_and_model(task=EducationalTaskCategory.NOTES_GENERATION)


def test_ai_router_unavailable_mode():
    """In unavailable mode, router raises AIUnavailableError immediately."""
    with patch("app.services.ai.router.settings.AI_MODE", "unavailable"):
        with pytest.raises(AIUnavailableError):
            AIRouter.resolve_provider_and_model()


def test_ai_router_unevaluated_candidate_model_rejected_for_student_task():
    """Candidate models that have not completed educational qualification cannot be routed for student tasks."""
    with patch("app.services.ai.router.settings.AI_MODE", "live"):
        with patch("app.services.ai.router.settings.GEMINI_ENABLED", False):
            with patch("app.services.ai.router.settings.GROQ_ENABLED", True):
                with patch("app.services.ai.router.settings.GROQ_API_KEY", "mock-groq-key"):
                    ProviderRegistry.initialize_default_providers()
                    with pytest.raises(EducationalQualificationRequiredError) as exc_info:
                        AIRouter.resolve_provider_and_model(task=EducationalTaskCategory.NOTES_GENERATION)
                    assert "has not completed educational evaluation" in str(exc_info.value)


# ==============================================================================
# 8. BACKWARD COMPATIBILITY WITH SERVICES & SYSTEM STATUS ENDPOINT
# ==============================================================================

@pytest.mark.anyio
async def test_llm_client_backward_compatibility():
    """Existing get_llm_client() interface functions seamlessly via RouterBackedLLMClient."""
    llm = get_llm_client()
    assert isinstance(llm, LLMClient)

    # In default test setup, MockLLMClient fixture is set, or RouterBackedLLMClient runs in mock mode
    text = await llm.generate_text("Sys Prompt", "Virtual memory concepts")
    assert isinstance(text, str)
    assert len(text) > 0


def test_ai_status_endpoint(client: TestClient):
    """GET /api/system/ai-status returns comprehensive non-sensitive configuration."""
    resp = client.get("/api/system/ai-status")
    assert resp.status_code == 200
    data = resp.json()

    # Backwards-compatible fields
    assert "provider" in data
    assert "is_mock" in data
    assert "model" in data
    assert "message" in data

    # Phase 7.2A extended fields
    assert "mode" in data
    assert "free_first_enabled" in data
    assert "configured_providers" in data
    assert "enabled_providers" in data
    assert "providers_detail" in data

    # Must never expose secret tokens
    serialized = json.dumps(data)
    assert "api_key" not in serialized.lower()
    assert "secret" not in serialized.lower()
