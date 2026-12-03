"""Base abstract interface for all AI providers.
"""

from abc import ABC, abstractmethod
from typing import TypeVar, Type, Optional, Tuple, Any
from pydantic import BaseModel

from app.services.ai.types import (
    AIResponseMetadata,
    ProviderCapability,
    AIProviderID,
)

T = TypeVar("T", bound=BaseModel)


class BaseAIProvider(ABC):
    """Abstract interface defining standard operations for any AI provider adapter."""

    provider_id: str
    display_name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Returns True if the required credentials and settings are present."""
        pass

    @abstractmethod
    def get_capabilities(self, model: Optional[str] = None) -> ProviderCapability:
        """Returns the capability profile of the given model under this provider."""
        pass

    @abstractmethod
    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any
    ) -> Tuple[str, AIResponseMetadata]:
        """Generates plain text with normalized metadata."""
        pass

    @abstractmethod
    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: Type[T],
        model: Optional[str] = None,
        correlation_id: Optional[str] = None,
        **kwargs: Any
    ) -> Tuple[T, AIResponseMetadata]:
        """Generates structured output, validated against response_schema, with normalized metadata."""
        pass
