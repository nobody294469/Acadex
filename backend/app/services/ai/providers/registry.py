"""Central Provider Registry managing provider adapters and their activation states.
"""

from typing import Dict, List, Optional
from pydantic import BaseModel

from app.core.config import settings
from app.services.ai.base import BaseAIProvider
from app.services.ai.types import AIProviderID
from app.services.ai.providers.mock_provider import MockProvider
from app.services.ai.providers.gemini_provider import GeminiProvider
from app.services.ai.providers.groq_provider import GroqProvider
from app.services.ai.providers.openrouter_provider import OpenRouterProvider
from app.services.ai.providers.cloudflare_provider import CloudflareProvider


class ProviderStatus(BaseModel):
    provider_id: str
    display_name: str
    is_configured: bool
    is_enabled: bool
    default_model: str
    supported_models: List[str]


class ProviderRegistry:
    """Registry maintaining initialized provider adapters."""

    _providers: Dict[str, BaseAIProvider] = {}

    @classmethod
    def initialize_default_providers(cls) -> None:
        """Instantiates default adapters from configuration without making remote network calls."""
        cls._providers = {
            AIProviderID.MOCK.value: MockProvider(),
            AIProviderID.GEMINI.value: GeminiProvider(
                api_key=settings.GEMINI_API_KEY,
                default_model=settings.GEMINI_MODEL
            ),
            AIProviderID.GROQ.value: GroqProvider(
                api_key=getattr(settings, "GROQ_API_KEY", None),
                default_model=getattr(settings, "GROQ_MODEL", None)
            ),
            AIProviderID.OPENROUTER.value: OpenRouterProvider(
                api_key=getattr(settings, "OPENROUTER_API_KEY", None),
                default_model=getattr(settings, "OPENROUTER_MODEL", None)
            ),
            AIProviderID.CLOUDFLARE.value: CloudflareProvider(
                account_id=getattr(settings, "CLOUDFLARE_ACCOUNT_ID", None),
                api_token=getattr(settings, "CLOUDFLARE_API_TOKEN", None),
                default_model=getattr(settings, "CLOUDFLARE_MODEL", None)
            ),
        }

    @classmethod
    def register(cls, provider: BaseAIProvider) -> None:
        """Registers or overrides a provider adapter (useful for tests and dependency injection)."""
        cls._providers[provider.provider_id] = provider

    @classmethod
    def get(cls, provider_id: str) -> Optional[BaseAIProvider]:
        """Retrieves an initialized provider adapter by identifier."""
        if not cls._providers:
            cls.initialize_default_providers()
        return cls._providers.get(provider_id)

    @classmethod
    def get_provider_status(cls, provider_id: str) -> Optional[ProviderStatus]:
        """Returns non-sensitive metadata and configuration status for a provider."""
        provider = cls.get(provider_id)
        if not provider:
            return None

        # Determine enabled status based on settings
        is_enabled = False
        default_model = ""
        if provider_id == AIProviderID.MOCK.value:
            is_enabled = True
            default_model = "mock-academic-engine"
        elif provider_id == AIProviderID.GEMINI.value:
            is_enabled = getattr(settings, "GEMINI_ENABLED", True) and provider.is_configured()
            default_model = getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")
        elif provider_id == AIProviderID.GROQ.value:
            is_enabled = getattr(settings, "GROQ_ENABLED", False) and provider.is_configured()
            default_model = getattr(settings, "GROQ_MODEL", "openai/gpt-oss-120b")
        elif provider_id == AIProviderID.OPENROUTER.value:
            is_enabled = getattr(settings, "OPENROUTER_ENABLED", False) and provider.is_configured()
            default_model = getattr(settings, "OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
        elif provider_id == AIProviderID.CLOUDFLARE.value:
            is_enabled = getattr(settings, "CLOUDFLARE_ENABLED", False) and provider.is_configured()
            default_model = getattr(settings, "CLOUDFLARE_MODEL", "@cf/google/gemma-4-26b-a4b-it")

        from app.services.ai.model_registry import ModelRegistry
        supported_models = [m.model_id for m in ModelRegistry.list_models(provider_id=provider_id)]

        return ProviderStatus(
            provider_id=provider.provider_id,
            display_name=provider.display_name,
            is_configured=provider.is_configured(),
            is_enabled=is_enabled,
            default_model=default_model,
            supported_models=supported_models
        )

    @classmethod
    def list_statuses(cls) -> List[ProviderStatus]:
        """Lists configuration statuses for all registered providers."""
        if not cls._providers:
            cls.initialize_default_providers()
        return [cls.get_provider_status(pid) for pid in cls._providers if cls.get_provider_status(pid) is not None]
