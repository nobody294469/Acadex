"""Cloud-First Multi-Provider AI Architecture Package.
"""

from app.services.ai.types import (
    AIProviderID,
    AIMode,
    ModelQualificationStatus,
    EducationalTaskCategory,
    EducationalRiskLevel,
    AIUsageMetadata,
    AIResponseMetadata,
    ProviderCapability,
    ModelInfo,
)
from app.services.ai.errors import (
    AIError,
    ProviderNotConfiguredError,
    InvalidCredentialsError,
    UnsupportedModelError,
    UnsupportedCapabilityError,
    AITimeoutError,
    AINetworkError,
    ProviderUnavailableError,
    AIRateLimitError,
    InvalidStructuredOutputError,
    ModelNotPermittedError,
    FreeTierEligibilityError,
    EducationalQualificationRequiredError,
    AIUnavailableError,
)
from app.services.ai.base import BaseAIProvider
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.registry import ProviderRegistry, ProviderStatus
from app.services.ai.router import AIRouter

__all__ = [
    "AIProviderID",
    "AIMode",
    "ModelQualificationStatus",
    "EducationalTaskCategory",
    "EducationalRiskLevel",
    "AIUsageMetadata",
    "AIResponseMetadata",
    "ProviderCapability",
    "ModelInfo",
    "AIError",
    "ProviderNotConfiguredError",
    "InvalidCredentialsError",
    "UnsupportedModelError",
    "UnsupportedCapabilityError",
    "AITimeoutError",
    "AINetworkError",
    "ProviderUnavailableError",
    "AIRateLimitError",
    "InvalidStructuredOutputError",
    "ModelNotPermittedError",
    "FreeTierEligibilityError",
    "EducationalQualificationRequiredError",
    "AIUnavailableError",
    "BaseAIProvider",
    "ModelRegistry",
    "ProviderRegistry",
    "ProviderStatus",
    "AIRouter",
]
