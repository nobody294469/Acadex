"""Phase 12B.2B offline regression tests for Gemini additionalProperties schema
handling, OpenAI-compatible reasoning_content diagnostics, and token accounting.
"""

import json
from types import SimpleNamespace
from typing import Dict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel, Field

from app.core.config import settings
from app.services.ai.errors import InvalidStructuredOutputError
from app.services.ai.providers.cloudflare_provider import CloudflareProvider
from app.services.ai.providers.gemini_provider import GeminiProvider


class _NestedExamSchema(BaseModel):
    question_text: str = Field(..., min_length=10)
    total_marks: int
    marks_allocation: Dict[str, int]


@pytest.mark.anyio
async def test_gemini_additional_properties_schema_uses_json_mode_and_validates(monkeypatch):
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    gem = GeminiProvider(api_key="synthetic-gemini-key", default_model="gemini-3.5-flash-lite")

    captured_configs = []

    async def fake_generate_content(model, contents, config):
        captured_configs.append(config)
        return SimpleNamespace(
            text=json.dumps({
                "question_text": "Explain I2C START and STOP conditions.",
                "total_marks": 5,
                "marks_allocation": {"START": 2, "STOP": 3},
            }),
            usage_metadata=SimpleNamespace(
                prompt_token_count=120,
                candidates_token_count=45,
                total_token_count=165,
            ),
            candidates=[SimpleNamespace(finish_reason="STOP")],
        )

    gem._client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate_content)))

    parsed, meta = await gem.generate_structured(
        system_prompt="You are an examiner.",
        user_prompt="Generate a 5-mark question.",
        response_schema=_NestedExamSchema,
        model="gemini-3.5-flash-lite",
    )

    assert parsed.total_marks == 5
    assert sum(parsed.marks_allocation.values()) == 5
    assert meta.usage.total_tokens == 165
    # Must NOT pass response_schema when additionalProperties is present
    assert len(captured_configs) == 1
    assert getattr(captured_configs[0], "response_schema", None) is None
    assert "additionalProperties" in (getattr(captured_configs[0], "system_instruction", "") or "")


@pytest.mark.anyio
async def test_gemini_still_rejects_malformed_output_strictly():
    gem = GeminiProvider(api_key="synthetic-gemini-key", default_model="gemini-3.5-flash-lite")

    async def fake_generate_content(model, contents, config):
        return SimpleNamespace(
            text=json.dumps({"question_text": "short", "total_marks": "bad-int"}),
            usage_metadata=SimpleNamespace(prompt_token_count=50, candidates_token_count=10, total_token_count=60),
            candidates=[SimpleNamespace(finish_reason="STOP")],
        )

    gem._client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate_content)))

    with pytest.raises(InvalidStructuredOutputError) as exc_info:
        await gem.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_schema=_NestedExamSchema,
        )
    assert exc_info.value.usage is not None
    assert exc_info.value.usage.total_tokens == 60


@pytest.mark.anyio
async def test_cloudflare_reasoning_content_empty_output_and_no_double_count(monkeypatch):
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    cf = CloudflareProvider(account_id="acc123", api_token="tok123")

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.headers = {}
    mock_resp.json.return_value = {
        "choices": [{
            "message": {"content": "", "reasoning_content": "Thinking step 1..."},
            "finish_reason": "length",
        }],
        "usage": {
            "prompt_tokens": 300,
            "completion_tokens": 1500,
            "total_tokens": 1800,
            "completion_tokens_details": {"reasoning_tokens": 1500},
        },
    }

    mock_client = AsyncMock()
    mock_client.__aenter__.return_value.post = AsyncMock(return_value=mock_resp)

    with patch("app.services.ai.providers.openai_compatible.httpx.AsyncClient", return_value=mock_client):
        with pytest.raises(InvalidStructuredOutputError) as exc_info:
            await cf.generate_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_schema=_NestedExamSchema,
                model="@cf/google/gemma-4-26b-a4b-it",
                reasoning_effort="low",
            )

    err = exc_info.value
    assert "truncated at max_tokens" in str(err)
    assert "reasoning_content emitted instead" in str(err)
    assert err.usage is not None
    assert err.usage.output_tokens == 1500
    assert err.usage.reasoning_tokens == 1500
    # Total tokens must NOT double-count reasoning_tokens on top of output_tokens
    assert err.usage.total_tokens == 1800
    assert err.usage.compute_units is not None and err.usage.compute_units > 0
