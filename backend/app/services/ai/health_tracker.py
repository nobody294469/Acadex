"""Thread-safe Provider and Model Health and Cooldown Tracker.

Tracks recent failure history, rate-limiting signals (HTTP 429), and dynamic cooldowns
without continuous background polling.
"""

from datetime import datetime, timezone, timedelta
from typing import Dict, Optional
import threading

from app.services.ai.types import ProviderHealthStatus
from app.services.ai.errors import (
    AIError,
    AIRateLimitError,
    InvalidCredentialsError,
    ProviderUnavailableError,
    AITimeoutError,
    InvalidStructuredOutputError,
)


class ProviderHealthInfo:
    def __init__(self, provider_id: str):
        self.provider_id = provider_id
        self.status: ProviderHealthStatus = ProviderHealthStatus.AVAILABLE
        self.consecutive_failures: int = 0
        self.cooldown_until: Optional[datetime] = None
        self.quota_reset_at: Optional[datetime] = None
        self.last_success_at: Optional[datetime] = None
        self.last_failure_at: Optional[datetime] = None
        self.last_error_category: Optional[str] = None
        self.last_error_message: Optional[str] = None


class AIHealthTracker:
    """Thread-safe health tracker for AI providers."""

    _lock = threading.Lock()
    _health_map: Dict[str, ProviderHealthInfo] = {}

    @classmethod
    def get_info(cls, provider_id: str) -> ProviderHealthInfo:
        with cls._lock:
            if provider_id not in cls._health_map:
                cls._health_map[provider_id] = ProviderHealthInfo(provider_id)
            return cls._health_map[provider_id]

    @classmethod
    def is_healthy(cls, provider_id: str) -> bool:
        """Determines if a provider is eligible to receive requests."""
        info = cls.get_info(provider_id)
        now = datetime.now(timezone.utc)

        # Permanent misconfiguration
        if info.status in (ProviderHealthStatus.INVALID_CREDENTIALS, ProviderHealthStatus.MISCONFIGURED, ProviderHealthStatus.DISABLED):
            return False

        # Check daily quota
        if info.status == ProviderHealthStatus.DAILY_QUOTA_EXHAUSTED:
            if info.quota_reset_at and now >= info.quota_reset_at:
                with cls._lock:
                    info.status = ProviderHealthStatus.AVAILABLE
                    info.consecutive_failures = 0
                return True
            return False

        # Check temporary cooldown
        if info.status in (ProviderHealthStatus.COOLING_DOWN, ProviderHealthStatus.TEMPORARILY_RATE_LIMITED, ProviderHealthStatus.UNAVAILABLE):
            if info.cooldown_until and now >= info.cooldown_until:
                with cls._lock:
                    info.status = ProviderHealthStatus.AVAILABLE
                return True
            return False

        return True

    @classmethod
    def record_success(cls, provider_id: str) -> None:
        """Records a successful request, clearing cooldowns and resetting failure counters."""
        with cls._lock:
            if provider_id not in cls._health_map:
                cls._health_map[provider_id] = ProviderHealthInfo(provider_id)
            info = cls._health_map[provider_id]
            info.status = ProviderHealthStatus.AVAILABLE
            info.consecutive_failures = 0
            info.cooldown_until = None
            info.last_success_at = datetime.now(timezone.utc)

    @classmethod
    def record_failure(cls, provider_id: str, error: Exception) -> None:
        """Updates health status and calculates dynamic cooldown based on error type."""
        now = datetime.now(timezone.utc)
        with cls._lock:
            if provider_id not in cls._health_map:
                cls._health_map[provider_id] = ProviderHealthInfo(provider_id)
            info = cls._health_map[provider_id]
            info.consecutive_failures += 1
            info.last_failure_at = now
            info.last_error_category = type(error).__name__
            info.last_error_message = str(error)

            if isinstance(error, InvalidCredentialsError):
                info.status = ProviderHealthStatus.INVALID_CREDENTIALS
                info.cooldown_until = None  # Requires admin intervention
            elif isinstance(error, AIRateLimitError):
                info.status = ProviderHealthStatus.TEMPORARILY_RATE_LIMITED
                # Honor explicit Retry-After if provided
                if error.retry_after_seconds and error.retry_after_seconds > 0:
                    info.cooldown_until = now + timedelta(seconds=error.retry_after_seconds)
                else:
                    # Exponential backoff cooldown: 15s, 30s, 60s, max 300s
                    seconds = min(300, 15 * (2 ** min(4, info.consecutive_failures - 1)))
                    info.cooldown_until = now + timedelta(seconds=seconds)
            elif isinstance(error, ProviderUnavailableError):
                info.status = ProviderHealthStatus.UNAVAILABLE
                info.cooldown_until = now + timedelta(seconds=20)
            elif isinstance(error, InvalidStructuredOutputError):
                # Local schema/JSON/max-token validation error does not indicate provider outage;
                # do not lock out the provider with a global cooldown.
                return
            elif isinstance(error, AITimeoutError):
                info.status = ProviderHealthStatus.COOLING_DOWN
                info.cooldown_until = now + timedelta(seconds=15)
            else:
                info.status = ProviderHealthStatus.COOLING_DOWN
                info.cooldown_until = now + timedelta(seconds=10)

    @classmethod
    def record_daily_quota_exhausted(cls, provider_id: str, reset_at: Optional[datetime] = None) -> None:
        """Records that provider has exhausted daily quota allowance."""
        now = datetime.now(timezone.utc)
        with cls._lock:
            if provider_id not in cls._health_map:
                cls._health_map[provider_id] = ProviderHealthInfo(provider_id)
            info = cls._health_map[provider_id]
            info.status = ProviderHealthStatus.DAILY_QUOTA_EXHAUSTED
            info.quota_reset_at = reset_at or (now + timedelta(hours=24))

    @classmethod
    def reset(cls, provider_id: Optional[str] = None) -> None:
        """Resets health tracking for testing and administration."""
        with cls._lock:
            if provider_id:
                cls._health_map.pop(provider_id, None)
            else:
                cls._health_map.clear()

    @classmethod
    def reset_all(cls) -> None:
        cls.reset()
