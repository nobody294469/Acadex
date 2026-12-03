"""Deterministic Mock Provider for offline development, automated testing, and labeled demos.
"""

import time
import uuid
from typing import TypeVar, Type, Optional, Tuple, Any
from pydantic import BaseModel

from app.services.ai.base import BaseAIProvider
from app.services.ai.types import (
    AIProviderID,
    AIResponseMetadata,
    AIUsageMetadata,
    ProviderCapability,
)

T = TypeVar("T", bound=BaseModel)


class MockProvider(BaseAIProvider):
    """Encapsulates the deterministic academic parsing and generation engine."""

    provider_id = AIProviderID.MOCK.value
    display_name = "Mock Academic Engine"

    def __init__(self):
        # Lazy import of MockLLMClient from llm_client to preserve complete mock logic
        from app.services.llm_client import MockLLMClient
        self._engine = MockLLMClient()

    def is_configured(self) -> bool:
        return True

    def get_capabilities(self, model: Optional[str] = None) -> ProviderCapability:
        return ProviderCapability(
            supports_structured_json=True,
            supports_native_json_schema=True,
            supports_streaming=False,
            supports_system_prompt=True,
            max_context_window=1000000,
            max_output_tokens=1000000,
        )

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any
    ) -> Tuple[str, AIResponseMetadata]:
        t0 = time.perf_counter()
        corr_id = correlation_id or str(uuid.uuid4())
        text = await self._engine.generate_text(system_prompt, user_prompt, **kwargs)
        latency_ms = (time.perf_counter() - t0) * 1000

        metadata = AIResponseMetadata(
            provider_id=self.provider_id,
            model_id=model or "mock-academic-engine",
            execution_mode="mock",
            correlation_id=corr_id,
            usage=AIUsageMetadata(
                input_tokens=len(user_prompt.split()),
                output_tokens=len(text.split()),
                total_tokens=len(user_prompt.split()) + len(text.split()),
                latency_ms=latency_ms,
            ),
            structured_validation_passed=True,
            latency_ms=latency_ms,
            provenance="mock",
        )
        return text, metadata

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any
    ) -> Tuple[T, AIResponseMetadata]:
        t0 = time.perf_counter()
        corr_id = correlation_id or str(uuid.uuid4())
        structured_obj = await self._engine.generate_structured(
            system_prompt, user_prompt, response_schema, **kwargs
        )
        latency_ms = (time.perf_counter() - t0) * 1000

        metadata = AIResponseMetadata(
            provider_id=self.provider_id,
            model_id=model or "mock-academic-engine",
            execution_mode="mock",
            correlation_id=corr_id,
            usage=AIUsageMetadata(
                input_tokens=len(user_prompt.split()),
                output_tokens=50,  # approximate
                total_tokens=len(user_prompt.split()) + 50,
                latency_ms=latency_ms,
            ),
            structured_validation_passed=True,
            latency_ms=latency_ms,
            provenance="mock",
        )
        return structured_obj, metadata
