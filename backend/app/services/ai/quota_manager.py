"""Persistent Quota Manager and Atomic Reservation Engine.

Enforces per-student, per-provider, and per-operation limits with race-safe reservations
backed by SQLite database persistence.
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple, Dict, Any, List
import uuid
import logging
import threading
from sqlmodel import Session, select, func, or_, and_

from app.core.config import settings
from app.models.ai_usage import AIOperation, AIQuotaReservation, AIProviderCall
from app.services.ai.errors import AIRateLimitError

logger = logging.getLogger("studiy.ai.quota")

_reservation_lock = threading.Lock()
_ACTIVE_RESERVATIONS: set[str] = set()
_RATE_LIMIT_HEADERS_LOCK = threading.Lock()
_PROVIDER_RATE_LIMIT_HEADERS: Dict[str, Dict[str, Any]] = {}

# Default Quota Policies
DEFAULT_STUDENT_HOURLY_OPS_LIMIT = getattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", 15)
DEFAULT_STUDENT_DAILY_OPS_LIMIT = 100
DEFAULT_STUDENT_DAILY_TOKEN_LIMIT = 150000
DEFAULT_STUDENT_MAX_CONCURRENT_OPS = 3

DEFAULT_PROVIDER_LIMITS: Dict[str, Dict[str, Any]] = {
    "gemini": {
        "requests_per_minute": 15,
        "requests_per_day": 1000,
        "tokens_per_minute": 250000,
        "tokens_per_day": None,  # Not published as a fixed global TPD; check AI Studio console
        "max_concurrency": 5,
        "quota_group": "google-ai-studio",
        "reset_schedule": "midnight_pt",
        "limits_verified": False,  # Account-specific in Google AI Studio
    },
    "groq": {
        "requests_per_minute": 30,
        "requests_per_day": 1000,
        "tokens_per_minute": 8000,
        "tokens_per_day": 200000,
        "max_concurrency": 5,
        "quota_group": "groq-free",
        "reset_schedule": "rolling_24h",
        "limits_verified": True,
    },
    "openrouter": {
        "requests_per_minute": 20,
        "requests_per_day": 50,  # Standard $0 tier (1,000 RPD requires >=10 lifetime credits)
        "tokens_per_minute": None,  # Not published globally; per-upstream-provider
        "tokens_per_day": None,
        "max_concurrency": 3,
        "quota_group": "openrouter-free",
        "reset_schedule": "rolling_24h",
        "limits_verified": True,
    },
    "cloudflare": {
        "requests_per_minute": None,  # Governed by daily 10,000 Neurons free pool
        "requests_per_day": None,
        "tokens_per_minute": None,
        "tokens_per_day": None,
        "neurons_per_day": 10000.0,
        "max_concurrency": 3,
        "quota_group": "cloudflare-workers-free",
        "reset_schedule": "00_00_utc",
        "limits_verified": True,
    },
    "mock": {
        "requests_per_minute": 10000,
        "requests_per_day": 100000,
        "tokens_per_minute": 100000000,
        "tokens_per_day": 1000000000,
        "max_concurrency": 100,
        "quota_group": "mock",
        "reset_schedule": "none",
        "limits_verified": True,
    },
}

MODEL_SPECIFIC_LIMITS: Dict[str, Dict[str, int]] = {
    "gemini-3.5-flash-lite": {
        "requests_per_minute": 15,
        "tokens_per_minute": 250000,
        "requests_per_day": 1000,
    },
    "gemini-2.5-flash": {
        "requests_per_minute": 15,
        "tokens_per_minute": 1000000,
        "requests_per_day": 1500,
    },
    "gemini-3.8-flash": {
        "requests_per_minute": 15,
        "tokens_per_minute": 1000000,
        "requests_per_day": 1500,
    },
    "openai/gpt-oss-120b": {
        "requests_per_minute": 30,
        "tokens_per_minute": 8000,
        "requests_per_day": 1000,
        "tokens_per_day": 200000,
    },
    "openai/gpt-oss-20b": {
        "requests_per_minute": 30,
        "tokens_per_minute": 8000,
        "requests_per_day": 1000,
        "tokens_per_day": 200000,
    },
    "qwen/qwen3.8-27b": {
        "requests_per_minute": 30,
        "tokens_per_minute": 8000,
        "requests_per_day": 1000,
        "tokens_per_day": 200000,
    },
    "meta-llama/llama-4-scout-17b-16e-instruct": {
        "requests_per_minute": 30,
        "tokens_per_minute": 30000,
        "requests_per_day": 1000,
        "tokens_per_day": 500000,
    },
    "google/gemma-4-31b-it:free": {
        "requests_per_minute": 20,
        "tokens_per_minute": 40000,
        "requests_per_day": 50,
    },
}


class AIQuotaManager:
    """Manages persistent AI usage queries, pre-flight checks, and atomic quota reservations."""

    # Maps active operation_id -> reservation_id so an operation and its own reservation
    # are counted as 1 concurrent slot, while distinct operations/reservations count separately.
    _op_to_reservation: Dict[str, str] = {}

    @classmethod
    def get_effective_student_limits(cls) -> Tuple[int, int, int, int]:
        """Returns (hourly_ops, daily_ops, daily_tokens, max_concurrent) from backend settings."""
        hourly = int(getattr(settings, "HOURLY_GENERATION_LIMIT_PER_STUDENT", DEFAULT_STUDENT_HOURLY_OPS_LIMIT))
        daily_ops = int(getattr(settings, "DAILY_GENERATION_LIMIT_PER_STUDENT", DEFAULT_STUDENT_DAILY_OPS_LIMIT))
        daily_tokens = int(getattr(settings, "DAILY_TOKEN_LIMIT_PER_STUDENT", DEFAULT_STUDENT_DAILY_TOKEN_LIMIT))
        max_concurrent = int(getattr(settings, "MAX_CONCURRENT_OPS_PER_STUDENT", DEFAULT_STUDENT_MAX_CONCURRENT_OPS))
        return hourly, daily_ops, daily_tokens, max_concurrent

    @classmethod
    def _format_reset_delta(cls, target_dt: Optional[datetime], now: datetime) -> str:
        if not target_dt:
            return "periodically"
        t = target_dt if target_dt.tzinfo else target_dt.replace(tzinfo=timezone.utc)
        secs = max(0, int((t - now).total_seconds()))
        if secs < 60:
            return f"in {secs}s ({t.strftime('%H:%M:%S UTC')})"
        mins = secs // 60
        if mins < 60:
            return f"in {mins}m ({t.strftime('%H:%M UTC')})"
        hrs = mins // 60
        rem_m = mins % 60
        return f"in {hrs}h {rem_m}m ({t.strftime('%Y-%m-%d %H:%M UTC')})"

    @classmethod
    def get_student_quota_snapshot(
        cls,
        session: Session,
        student_id: Optional[int],
        exclude_operation_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Returns mode-aware persistent quota usage and accurate rolling-window reset times."""
        hourly_limit, daily_ops_limit, daily_token_limit, max_concurrent_limit = cls.get_effective_student_limits()
        is_mock_mode = (getattr(settings, "AI_MODE", "mock") or "mock").strip().lower() == "mock"
        now = datetime.now(timezone.utc)
        one_hour_ago = now - timedelta(hours=1)
        one_day_ago = now - timedelta(days=1)

        if not student_id:
            return {
                "hourly_limit": hourly_limit,
                "hourly_used": 0,
                "hourly_remaining": hourly_limit,
                "hourly_resets_at": None,
                "daily_ops_limit": daily_ops_limit,
                "daily_ops_used": 0,
                "daily_ops_remaining": daily_ops_limit,
                "daily_resets_at": None,
                "daily_token_limit": daily_token_limit,
                "daily_tokens_used": 0,
                "daily_tokens_reserved": 0,
                "daily_tokens_remaining": daily_token_limit,
                "max_concurrent": max_concurrent_limit,
                "active_concurrent": 0,
                "next_available_at": None,
                "next_available_text": None,
                "window_semantics": "rolling_1h_and_24h",
                "accounting_scope": "mock" if is_mock_mode else "live_only",
            }

        def _op_mode_filter(stmt):
            if exclude_operation_id:
                stmt = stmt.where(AIOperation.operation_id != exclude_operation_id)
            if is_mock_mode:
                return stmt
            return stmt.where(AIOperation.execution_mode != "mock")

        def _res_mode_filter(stmt):
            if is_mock_mode:
                return stmt
            return stmt.where(AIQuotaReservation.provider_id != "mock")

        counted_op_filter = or_(
            AIOperation.status.in_(["completed", "in_progress", "uncertain_consumed"]),
            AIOperation.actual_calls_count > 0,
            AIOperation.unknown_tokens_count > 0,
        )

        active_op_ids = session.exec(
            _op_mode_filter(
                select(AIOperation.operation_id).where(
                    AIOperation.student_id == student_id,
                    AIOperation.status == "in_progress",
                    AIOperation.created_at >= (now - timedelta(minutes=5)),
                )
            )
        ).all()
        active_ops_count = len(active_op_ids)

        active_res_ids = session.exec(
            _res_mode_filter(
                select(AIQuotaReservation.reservation_id).where(
                    AIQuotaReservation.student_id == student_id,
                    AIQuotaReservation.status == "active",
                    AIQuotaReservation.expires_at > now,
                )
            )
        ).all()
        active_res_count = len(active_res_ids)

        hourly_ops_count = session.exec(
            _op_mode_filter(
                select(func.count(AIOperation.id)).where(
                    AIOperation.student_id == student_id,
                    AIOperation.created_at >= one_hour_ago,
                    counted_op_filter,
                )
            )
        ).one()

        daily_ops_count = session.exec(
            _op_mode_filter(
                select(func.count(AIOperation.id)).where(
                    AIOperation.student_id == student_id,
                    AIOperation.created_at >= one_day_ago,
                    counted_op_filter,
                )
            )
        ).one()

        daily_tokens_used = session.exec(
            _op_mode_filter(
                select(func.coalesce(func.sum(AIOperation.total_tokens), 0)).where(
                    AIOperation.student_id == student_id,
                    AIOperation.created_at >= one_day_ago,
                    counted_op_filter,
                )
            )
        ).one() or 0

        active_res_tokens = session.exec(
            _res_mode_filter(
                select(func.coalesce(func.sum(AIQuotaReservation.reserved_tokens), 0)).where(
                    AIQuotaReservation.student_id == student_id,
                    AIQuotaReservation.status.in_(["active", "uncertain_consumed"]),
                    AIQuotaReservation.expires_at > now,
                )
            )
        ).one() or 0

        oldest_hourly_ts = session.exec(
            _op_mode_filter(
                select(func.min(AIOperation.created_at)).where(
                    AIOperation.student_id == student_id,
                    AIOperation.created_at >= one_hour_ago,
                    counted_op_filter,
                )
            )
        ).one()

        oldest_daily_ts = session.exec(
            _op_mode_filter(
                select(func.min(AIOperation.created_at)).where(
                    AIOperation.student_id == student_id,
                    AIOperation.created_at >= one_day_ago,
                    counted_op_filter,
                )
            )
        ).one()

        hourly_resets_at = (oldest_hourly_ts + timedelta(hours=1)) if oldest_hourly_ts else None
        daily_resets_at = (oldest_daily_ts + timedelta(days=1)) if oldest_daily_ts else None

        hourly_used = int(hourly_ops_count + active_res_count)
        daily_ops_used = int(daily_ops_count + active_res_count)
        daily_tokens_used_int = int(daily_tokens_used)
        active_res_tokens_int = int(active_res_tokens)
        # Identity-aware concurrency: a reservation linked to an active operation_id is the same
        # logical execution; unlinked active reservations count as separate concurrent slots.
        linked_res_ids = {
            cls._op_to_reservation[op_id]
            for op_id in active_op_ids
            if op_id in cls._op_to_reservation
        }
        unlinked_res_ids = [rid for rid in active_res_ids if rid not in linked_res_ids]
        active_concurrent = int(len(active_op_ids) + len(unlinked_res_ids))

        next_dt: Optional[datetime] = None
        if daily_ops_used >= daily_ops_limit or (daily_tokens_used_int + active_res_tokens_int) >= daily_token_limit:
            next_dt = daily_resets_at
        elif hourly_used >= hourly_limit:
            next_dt = hourly_resets_at

        return {
            "hourly_limit": hourly_limit,
            "hourly_used": hourly_used,
            "hourly_remaining": max(0, hourly_limit - hourly_used),
            "hourly_resets_at": hourly_resets_at.replace(tzinfo=timezone.utc).isoformat() if hourly_resets_at else None,
            "daily_ops_limit": daily_ops_limit,
            "daily_ops_used": daily_ops_used,
            "daily_ops_remaining": max(0, daily_ops_limit - daily_ops_used),
            "daily_resets_at": daily_resets_at.replace(tzinfo=timezone.utc).isoformat() if daily_resets_at else None,
            "daily_token_limit": daily_token_limit,
            "daily_tokens_used": daily_tokens_used_int,
            "daily_tokens_reserved": active_res_tokens_int,
            "daily_tokens_remaining": max(0, daily_token_limit - daily_tokens_used_int - active_res_tokens_int),
            "max_concurrent": max_concurrent_limit,
            "active_concurrent": active_concurrent,
            "next_available_at": next_dt.replace(tzinfo=timezone.utc).isoformat() if next_dt else None,
            "next_available_text": cls._format_reset_delta(next_dt, now) if next_dt else None,
            "window_semantics": "rolling_1h_and_24h",
            "accounting_scope": "mock" if is_mock_mode else "live_only",
        }

    @classmethod
    def get_active_operations_detail(
        cls,
        session: Session,
        student_id: Optional[int],
        exclude_operation_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Returns active in-progress AI operations for clear student-facing concurrency diagnostics."""
        if not student_id:
            return []
        is_mock_mode = (getattr(settings, "AI_MODE", "mock") or "mock").strip().lower() == "mock"
        now = datetime.now(timezone.utc)
        stmt = select(AIOperation).where(
            AIOperation.student_id == student_id,
            AIOperation.status == "in_progress",
            AIOperation.created_at >= (now - timedelta(minutes=5)),
        )
        if exclude_operation_id:
            stmt = stmt.where(AIOperation.operation_id != exclude_operation_id)
        if not is_mock_mode:
            stmt = stmt.where(AIOperation.execution_mode != "mock")
        rows = session.exec(stmt.order_by(AIOperation.created_at.desc())).all()
        return [
            {
                "operation_id": r.operation_id,
                "task_category": r.task_category,
                "subject_id": r.subject_id,
                "execution_mode": r.execution_mode,
                "status": r.status,
                "created_at": r.created_at.replace(tzinfo=timezone.utc).isoformat() if r.created_at else None,
            }
            for r in rows
        ]

    @classmethod
    def check_student_quota(
        cls,
        session: Session,
        student_id: Optional[int],
        estimated_tokens: int = 4096,
        exclude_operation_id: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Validates that student has not exceeded hourly/daily operation or token allowances,
        separating mock-mode operations from live-mode allowances and computing accurate rolling reset times.
        """
        if not student_id:
            return True, ""

        snap = cls.get_student_quota_snapshot(session, student_id, exclude_operation_id=exclude_operation_id)
        now = datetime.now(timezone.utc)

        if snap["active_concurrent"] >= snap["max_concurrent"]:
            active_details = cls.get_active_operations_detail(
                session, student_id, exclude_operation_id=exclude_operation_id
            )
            if active_details:
                top = active_details[0]
                task_lbl = str(top.get("task_category") or "AI generation").replace("_", " ")
                return (
                    False,
                    f"Maximum concurrent AI operations limit ({snap['max_concurrent']}) reached: "
                    f"'{task_lbl}' is currently in progress. Please wait for it to finish or cancel it.",
                )
            return False, f"Maximum concurrent AI operations limit ({snap['max_concurrent']}) reached. Please wait for active generations to finish."

        if snap["hourly_used"] >= snap["hourly_limit"]:
            reset_dt = datetime.fromisoformat(snap["hourly_resets_at"]) if snap["hourly_resets_at"] else None
            return False, f"Hourly generation limit reached ({snap['hourly_limit']} operations/hr). Next local slot available {cls._format_reset_delta(reset_dt, now)}."

        if snap["daily_ops_used"] >= snap["daily_ops_limit"]:
            reset_dt = datetime.fromisoformat(snap["daily_resets_at"]) if snap["daily_resets_at"] else None
            return False, f"Daily generation limit reached ({snap['daily_ops_limit']} operations/day). Next local slot available {cls._format_reset_delta(reset_dt, now)}."

        used_and_reserved = snap["daily_tokens_used"] + snap["daily_tokens_reserved"]
        if (used_and_reserved + estimated_tokens) > snap["daily_token_limit"]:
            reset_dt = datetime.fromisoformat(snap["daily_resets_at"]) if snap["daily_resets_at"] else None
            return False, f"Daily token budget exhausted ({used_and_reserved:,} / {snap['daily_token_limit']:,} tokens). Next local budget available {cls._format_reset_delta(reset_dt, now)}."

        # Hosted beta per-student tighter ceiling + global application ceilings
        if (getattr(settings, "DEPLOYMENT_MODE", "personal_local") or "personal_local").strip().lower() == "hosted_beta":
            h_lim = min(snap["hourly_limit"], getattr(settings, "HOSTED_PER_STUDENT_HOURLY_AI_LIMIT", 8))
            d_lim = min(snap["daily_ops_limit"], getattr(settings, "HOSTED_PER_STUDENT_DAILY_AI_LIMIT", 20))
            t_lim = min(snap["daily_token_limit"], getattr(settings, "HOSTED_PER_STUDENT_DAILY_TOKEN_LIMIT", 40000))
            if snap["hourly_used"] >= h_lim:
                return False, f"Hosted beta hourly limit reached ({h_lim} operations/hr)."
            if snap["daily_ops_used"] >= d_lim:
                return False, f"Hosted beta daily limit reached ({d_lim} operations/day)."
            if (used_and_reserved + estimated_tokens) > t_lim:
                return False, f"Hosted beta daily token budget reached ({used_and_reserved:,} / {t_lim:,} tokens)."

            one_hour_ago = now - timedelta(hours=1)
            one_day_ago = now - timedelta(hours=24)
            global_filter = and_(
                AIOperation.execution_mode != "mock",
                or_(
                    AIOperation.status.in_(["completed", "in_progress", "uncertain_consumed"]),
                    AIOperation.actual_calls_count > 0,
                    AIOperation.unknown_tokens_count > 0,
                ),
            )
            g_conc = session.exec(
                select(func.count(AIOperation.id)).where(
                    AIOperation.status == "in_progress",
                    AIOperation.created_at >= (now - timedelta(minutes=5)),
                    AIOperation.execution_mode != "mock",
                    *( [AIOperation.operation_id != exclude_operation_id] if exclude_operation_id else [] ),
                )
            ).one()
            if g_conc >= getattr(settings, "HOSTED_MAX_CONCURRENT_GLOBAL", 2):
                return False, "Hosted beta is currently busy with other student requests. Please retry in a moment."
            g_hourly = session.exec(
                select(func.count(AIOperation.id)).where(AIOperation.created_at >= one_hour_ago, global_filter)
            ).one()
            if g_hourly >= getattr(settings, "HOSTED_GLOBAL_HOURLY_AI_LIMIT", 60):
                return False, "Hosted beta global hourly AI capacity reached. Please try again later."
            g_daily = session.exec(
                select(func.count(AIOperation.id)).where(AIOperation.created_at >= one_day_ago, global_filter)
            ).one()
            if g_daily >= getattr(settings, "HOSTED_GLOBAL_DAILY_AI_LIMIT", 300):
                return False, "Hosted beta global daily AI capacity reached. Saved resources remain accessible."
            g_tokens = session.exec(
                select(func.coalesce(func.sum(AIOperation.total_tokens), 0)).where(AIOperation.created_at >= one_day_ago, global_filter)
            ).one() or 0
            if (g_tokens + estimated_tokens) > getattr(settings, "HOSTED_GLOBAL_DAILY_TOKEN_LIMIT", 600000):
                return False, "Hosted beta global daily token ceiling reached. Saved resources remain accessible."

        return True, ""

    @classmethod
    def check_provider_quota(
        cls,
        session: Session,
        provider_id: str,
        model_id: Optional[str] = None,
        estimated_tokens: int = 4096
    ) -> Tuple[bool, str]:
        """Comprehensive multi-tier quota validation for providers:
        - Requests per minute (RPM)
        - Requests per day (RPD)
        - Tokens per minute (TPM)
        - Tokens per day (TPD)
        - Provider concurrency limits
        - Shared account-level quota pool
        - Model-specific limits
        """
        limits = DEFAULT_PROVIDER_LIMITS.get(provider_id, {})
        rpm_limit = limits.get("requests_per_minute")
        rpd_limit = limits.get("requests_per_day")
        tpm_limit = limits.get("tokens_per_minute")
        tpd_limit = limits.get("tokens_per_day")
        neurons_daily_limit = limits.get("neurons_per_day")
        max_concurrency = limits.get("max_concurrency", 5)
        quota_group = limits.get("quota_group", provider_id)
        reset_schedule = limits.get("reset_schedule", "rolling_24h")

        now = datetime.now(timezone.utc)
        one_minute_ago = now - timedelta(seconds=60)
        if reset_schedule == "00_00_utc":
            daily_window_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            daily_window_start = now - timedelta(days=1)

        # 1. Provider concurrency check (active in-flight reservations across all students)
        active_provider_res = session.exec(
            select(func.count(AIQuotaReservation.id))
            .where(
                AIQuotaReservation.provider_id == provider_id,
                AIQuotaReservation.status == "active",
                AIQuotaReservation.expires_at > now
            )
        ).one()
        if active_provider_res >= max_concurrency:
            return False, f"Provider '{provider_id}' maximum concurrency limit ({max_concurrency}) reached."

        # 2. RPM check (calls in last 60s + active reservations)
        recent_calls_count = session.exec(
            select(func.count(AIProviderCall.id))
            .where(
                AIProviderCall.provider_id == provider_id,
                AIProviderCall.created_at >= one_minute_ago
            )
        ).one()
        if rpm_limit is not None and (recent_calls_count + active_provider_res) >= rpm_limit:
            return False, f"Provider '{provider_id}' rate limit reached ({recent_calls_count + active_provider_res}/{rpm_limit} RPM)."

        # 3. RPD check (calls in daily window)
        daily_calls_count = session.exec(
            select(func.count(AIProviderCall.id))
            .where(
                AIProviderCall.provider_id == provider_id,
                AIProviderCall.created_at >= daily_window_start
            )
        ).one()
        if rpd_limit is not None and daily_calls_count >= rpd_limit:
            return False, f"Provider '{provider_id}' daily request limit reached ({daily_calls_count}/{rpd_limit} RPD)."

        # 4. TPM check (tokens in last 60s + active & uncertain reservation tokens + estimated_tokens)
        recent_tokens = session.exec(
            select(func.sum(AIProviderCall.total_tokens))
            .where(
                AIProviderCall.provider_id == provider_id,
                AIProviderCall.created_at >= one_minute_ago
            )
        ).one() or 0
        active_res_tokens = session.exec(
            select(func.sum(AIQuotaReservation.reserved_tokens))
            .where(
                AIQuotaReservation.provider_id == provider_id,
                AIQuotaReservation.status.in_(["active", "uncertain_consumed"]),
                AIQuotaReservation.expires_at > now
            )
        ).one() or 0
        if tpm_limit is not None and (recent_tokens + active_res_tokens + estimated_tokens) > tpm_limit:
            return False, f"Provider '{provider_id}' TPM limit exceeded ({recent_tokens + active_res_tokens:,} + {estimated_tokens} > {tpm_limit:,} TPM)."

        # 5. TPD check (tokens in daily window)
        daily_tokens = session.exec(
            select(func.sum(AIProviderCall.total_tokens))
            .where(
                AIProviderCall.provider_id == provider_id,
                AIProviderCall.created_at >= daily_window_start
            )
        ).one() or 0
        if tpd_limit is not None and (daily_tokens + estimated_tokens) > tpd_limit:
            return False, f"Provider '{provider_id}' daily token budget reached ({daily_tokens:,} / {tpd_limit:,} TPD)."

        # 5b. Provider-specific compute units check (e.g. Cloudflare 10,000 Neurons/day, reset 00:00 UTC)
        if neurons_daily_limit is not None and provider_id == "cloudflare":
            from app.services.ai.providers.cloudflare_provider import CloudflareProvider
            daily_calls = session.exec(
                select(AIProviderCall).where(
                    AIProviderCall.provider_id == provider_id,
                    AIProviderCall.created_at >= daily_window_start,
                )
            ).all()
            used_neurons = sum(
                CloudflareProvider.estimate_neurons(
                    c.requested_model,
                    c.input_tokens or 0,
                    c.output_tokens if c.output_tokens is not None else (c.total_tokens or 0),
                )
                for c in daily_calls
            )
            reserved_neurons = CloudflareProvider.estimate_neurons(
                model_id or "",
                0,
                int(active_res_tokens + estimated_tokens),
            )
            if (used_neurons + reserved_neurons) > neurons_daily_limit:
                return False, (
                    f"Provider '{provider_id}' daily Neurons budget reached "
                    f"({used_neurons:.1f} used + {reserved_neurons:.1f} est > {neurons_daily_limit:,.0f} Neurons/day)."
                )

        # 6. Shared Account-Level Quota Group check
        group_providers = [p for p, cfg in DEFAULT_PROVIDER_LIMITS.items() if cfg.get("quota_group") == quota_group]
        if len(group_providers) > 1 and rpm_limit is not None:
            group_recent_calls = session.exec(
                select(func.count(AIProviderCall.id))
                .where(
                    AIProviderCall.provider_id.in_(group_providers),
                    AIProviderCall.created_at >= one_minute_ago
                )
            ).one()
            if group_recent_calls >= rpm_limit:
                return False, f"Shared account quota group '{quota_group}' RPM limit reached ({group_recent_calls}/{rpm_limit})."

        # 7. Model-specific limit check (if configured)
        if model_id and model_id in MODEL_SPECIFIC_LIMITS:
            m_limits = MODEL_SPECIFIC_LIMITS[model_id]
            m_rpm = m_limits.get("requests_per_minute")
            if m_rpm:
                m_recent_calls = session.exec(
                    select(func.count(AIProviderCall.id))
                    .where(
                        AIProviderCall.requested_model == model_id,
                        AIProviderCall.created_at >= one_minute_ago
                    )
                ).one()
                if m_recent_calls >= m_rpm:
                    return False, f"Model '{model_id}' rate limit reached ({m_recent_calls}/{m_rpm} RPM)."
            m_rpd = m_limits.get("requests_per_day")
            if m_rpd:
                m_daily_calls = session.exec(
                    select(func.count(AIProviderCall.id))
                    .where(
                        AIProviderCall.requested_model == model_id,
                        AIProviderCall.created_at >= daily_window_start
                    )
                ).one()
                if m_daily_calls >= m_rpd:
                    return False, f"Model '{model_id}' daily request limit reached ({m_daily_calls}/{m_rpd} RPD)."
            m_tpm = m_limits.get("tokens_per_minute")
            if m_tpm:
                m_recent_tokens = session.exec(
                    select(func.sum(AIProviderCall.total_tokens))
                    .where(
                        AIProviderCall.requested_model == model_id,
                        AIProviderCall.created_at >= one_minute_ago
                    )
                ).one() or 0
                if (m_recent_tokens + estimated_tokens) > m_tpm:
                    return False, f"Model '{model_id}' TPM limit exceeded ({m_recent_tokens:,} / {m_tpm:,} TPM)."
            m_tpd = m_limits.get("tokens_per_day")
            if m_tpd:
                m_daily_tokens = session.exec(
                    select(func.sum(AIProviderCall.total_tokens))
                    .where(
                        AIProviderCall.requested_model == model_id,
                        AIProviderCall.created_at >= daily_window_start
                    )
                ).one() or 0
                if (m_daily_tokens + estimated_tokens) > m_tpd:
                    return False, f"Model '{model_id}' daily token limit exceeded ({m_daily_tokens:,} / {m_tpd:,} TPD)."

        return True, ""

    @classmethod
    def check_provider_rpm(
        cls,
        session: Session,
        provider_id: str
    ) -> Tuple[bool, str]:
        """Validates that provider requests in the last 60 seconds do not exceed RPM safety limits.
        Backward-compatible delegate to check_provider_quota.
        """
        return cls.check_provider_quota(session, provider_id)

    @classmethod
    def reserve_quota(
        cls,
        session: Session,
        student_id: Optional[int],
        provider_id: str,
        model_id: str,
        task_category: str,
        estimated_tokens: int = 4096,
        timeout_seconds: int = 300,
        exclude_operation_id: Optional[str] = None,
    ) -> AIQuotaReservation:
        """Atomically validates quota and registers a reservation before provider invocation.
        Guarantees race-safe reservation across concurrent executions using SQLite persistence
        and synchronization locks.
        """
        with _reservation_lock:
            # 1. Cleanup expired reservations and stale interrupted operations
            cls.cleanup_expired_reservations(session)
            cls.cleanup_stale_in_progress_operations(session, include_all_on_startup=False)

            # 2. Validate student quota (excluding this operation's own in_progress row)
            if student_id:
                s_ok, s_msg = cls.check_student_quota(
                    session, student_id, estimated_tokens, exclude_operation_id=exclude_operation_id
                )
                if not s_ok:
                    raise AIRateLimitError(s_msg)

            # 3. Validate provider and model quota
            p_ok, p_msg = cls.check_provider_quota(session, provider_id, model_id, estimated_tokens)
            if not p_ok:
                raise AIRateLimitError(p_msg)

            now = datetime.now(timezone.utc)
            expires_at = now + timedelta(seconds=timeout_seconds)

            reservation = AIQuotaReservation(
                reservation_id=str(uuid.uuid4()),
                student_id=student_id,
                provider_id=provider_id,
                model_id=model_id,
                task_category=task_category,
                reserved_tokens=estimated_tokens,
                status="active",
                created_at=now,
                expires_at=expires_at
            )
            session.add(reservation)
            session.commit()
            session.refresh(reservation)
            if exclude_operation_id:
                cls._op_to_reservation[exclude_operation_id] = reservation.reservation_id
            _ACTIVE_RESERVATIONS.add(reservation.reservation_id)
        return reservation

    @classmethod
    def reconcile_reservation(
        cls,
        session: Session,
        reservation_id: str,
        actual_tokens: int
    ) -> None:
        """Reconciles reservation upon successful provider response."""
        res = session.exec(
            select(AIQuotaReservation)
            .where(AIQuotaReservation.reservation_id == reservation_id)
        ).first()

        _ACTIVE_RESERVATIONS.discard(reservation_id)
        if res:
            res.status = "reconciled"
            res.reconciled_at = datetime.now(timezone.utc)
            session.add(res)
            session.commit()

    @classmethod
    def release_reservation(
        cls,
        session: Session,
        reservation_id: str
    ) -> None:
        """Releases reservation when call is aborted without consuming provider quota."""
        _ACTIVE_RESERVATIONS.discard(reservation_id)
        res = session.exec(
            select(AIQuotaReservation)
            .where(AIQuotaReservation.reservation_id == reservation_id)
        ).first()

        if res and res.status == "active":
            res.status = "released"
            res.reconciled_at = datetime.now(timezone.utc)
            session.add(res)
            session.commit()

    @classmethod
    def record_uncertain_consumption(
        cls,
        session: Session,
        reservation_id: str,
        estimated_tokens: int
    ) -> None:
        """Preserves quota reservation for uncertain/timeout outcomes where tokens may have been consumed.
        Extends expires_at to 24 hours so that uncertain tokens remain counted against daily/hourly quota windows.
        """
        _ACTIVE_RESERVATIONS.discard(reservation_id)
        res = session.exec(
            select(AIQuotaReservation)
            .where(AIQuotaReservation.reservation_id == reservation_id)
        ).first()

        if res and res.status == "active":
            now = datetime.now(timezone.utc)
            res.status = "uncertain_consumed"
            res.reserved_tokens = estimated_tokens
            res.expires_at = now + timedelta(hours=24)
            res.reconciled_at = now
            session.add(res)
            session.commit()

    @classmethod
    def cleanup_expired_reservations(cls, session: Session) -> int:
        """Reclaims active and uncertain reservations past their expiration timestamp,
        skipping reservations with a live in-process lease.
        """
        now = datetime.now(timezone.utc)
        expired = session.exec(
            select(AIQuotaReservation)
            .where(
                AIQuotaReservation.status.in_(["active", "uncertain_consumed"]),
                AIQuotaReservation.expires_at < now
            )
        ).all()

        reclaimed = 0
        for res in expired:
            if res.status == "active" and res.reservation_id in _ACTIVE_RESERVATIONS:
                continue
            res.status = "expired"
            session.add(res)
            reclaimed += 1

        if reclaimed:
            session.commit()
        return reclaimed

    @classmethod
    def cleanup_stale_in_progress_operations(
        cls,
        session: Session,
        include_all_on_startup: bool = False,
    ) -> int:
        """Recovers interrupted in_progress AIOperation rows without erasing dispatched consumption."""
        now = datetime.now(timezone.utc)
        stmt = select(AIOperation).where(AIOperation.status == "in_progress")
        if not include_all_on_startup:
            stmt = stmt.where(AIOperation.created_at < (now - timedelta(minutes=5)))

        stale_ops = session.exec(stmt).all()
        recovered = 0
        for op in stale_ops:
            calls = session.exec(
                select(AIProviderCall).where(AIProviderCall.operation_id == op.operation_id)
            ).all()
            had_in_flight_call = any(c.status == "in_progress" for c in calls)
            if had_in_flight_call:
                op.status = "uncertain_consumed"
                op.unknown_tokens_count = max(1, op.unknown_tokens_count or 0)
                op.error_message = op.error_message or "Interrupted during provider dispatch (recovered)."
            else:
                op.status = "failed"
                op.error_message = op.error_message or "Interrupted before completion (stale operation recovered)."
            op.completed_at = now
            session.add(op)
            recovered += 1

        if recovered:
            session.commit()
        return recovered

    @classmethod
    def record_provider_rate_limit_headers(
        cls,
        provider_id: str,
        model_id: str,
        headers: Dict[str, Any],
    ) -> None:
        """Records provider-supplied rate-limit headers for live telemetry."""
        with _RATE_LIMIT_HEADERS_LOCK:
            _PROVIDER_RATE_LIMIT_HEADERS[provider_id] = {
                "model_id": model_id,
                "observed_at": datetime.now(timezone.utc).isoformat(),
                **headers,
            }

    @classmethod
    def get_provider_rate_limit_headers(cls, provider_id: str) -> Optional[Dict[str, Any]]:
        with _RATE_LIMIT_HEADERS_LOCK:
            entry = _PROVIDER_RATE_LIMIT_HEADERS.get(provider_id)
            return dict(entry) if entry else None

    @classmethod
    def get_providers_quota_telemetry(cls, session: Session) -> List[Dict[str, Any]]:
        """Returns per-provider quota limits (explicitly marking unknown limits),
        locally measured account usage, active reservations, health/cooldown, and model restrictions.
        """
        from app.services.ai.health_tracker import AIHealthTracker
        from app.services.ai.model_registry import ModelRegistry
        from app.services.ai.providers.registry import ProviderRegistry
        from app.services.ai.providers.cloudflare_provider import CloudflareProvider

        now = datetime.now(timezone.utc)
        results: List[Dict[str, Any]] = []

        for pid in ("gemini", "groq", "openrouter", "cloudflare"):
            status_obj = ProviderRegistry.get_provider_status(pid)
            h_info = AIHealthTracker.get_info(pid)
            limits = DEFAULT_PROVIDER_LIMITS.get(pid, {})
            reset_schedule = limits.get("reset_schedule", "rolling_24h")
            daily_start = (
                now.replace(hour=0, minute=0, second=0, microsecond=0)
                if reset_schedule == "00_00_utc"
                else now - timedelta(days=1)
            )

            daily_calls = session.exec(
                select(AIProviderCall).where(
                    AIProviderCall.provider_id == pid,
                    AIProviderCall.created_at >= daily_start,
                )
            ).all()
            calls_today = len(daily_calls)
            tokens_today = sum((c.total_tokens or 0) for c in daily_calls)
            neurons_today: Optional[float] = None
            if pid == "cloudflare":
                neurons_today = round(
                    sum(
                        CloudflareProvider.estimate_neurons(
                            c.requested_model,
                            c.input_tokens or 0,
                            c.output_tokens if c.output_tokens is not None else (c.total_tokens or 0),
                        )
                        for c in daily_calls
                    ),
                    2,
                )

            reserved_tokens = session.exec(
                select(func.coalesce(func.sum(AIQuotaReservation.reserved_tokens), 0)).where(
                    AIQuotaReservation.provider_id == pid,
                    AIQuotaReservation.status.in_(["active", "uncertain_consumed"]),
                    AIQuotaReservation.expires_at > now,
                )
            ).one() or 0

            model_restrictions: List[str] = []
            is_async_only = False
            for m in ModelRegistry.list_models(provider_id=pid):
                if m.is_slow_async_only:
                    is_async_only = True
                    model_restrictions.append(f"{m.model_id}: async-only (high latency)")
                if m.restricted_domains:
                    model_restrictions.append(f"{m.model_id}: restricted for {', '.join(m.restricted_domains)}")
                if m.allowed_domains:
                    model_restrictions.append(f"{m.model_id}: allowed only for {', '.join(m.allowed_domains)}")
                if m.requires_paid_plan:
                    model_restrictions.append(f"{m.model_id}: Workers Paid only (blocked)")

            # Compute next_eligible_text for 60s TPM/RPM pacing or cooldown
            next_eligible_dt = h_info.cooldown_until
            tpm_lim = limits.get("tokens_per_minute")
            if tpm_lim is not None:
                recent_min_calls = [c for c in daily_calls if c.created_at and (c.created_at.replace(tzinfo=timezone.utc) if c.created_at.tzinfo is None else c.created_at) >= (now - timedelta(seconds=60))]
                recent_min_tok = sum((c.total_tokens or 0) for c in recent_min_calls)
                if recent_min_tok >= max(1, int(tpm_lim * 0.85)) and recent_min_calls:
                    oldest_min = min((c.created_at.replace(tzinfo=timezone.utc) if c.created_at.tzinfo is None else c.created_at) for c in recent_min_calls)
                    tpm_reset = oldest_min + timedelta(seconds=60)
                    if next_eligible_dt is None or tpm_reset > next_eligible_dt:
                        next_eligible_dt = tpm_reset

            results.append({
                "provider_id": pid,
                "display_name": status_obj.display_name if status_obj else pid,
                "is_configured": status_obj.is_configured if status_obj else False,
                "is_enabled": status_obj.is_enabled if status_obj else False,
                "is_async_only": is_async_only,
                "default_model": status_obj.default_model if status_obj else "",
                "health_status": h_info.status.value,
                "cooldown_until": h_info.cooldown_until.isoformat() if h_info.cooldown_until else None,
                "next_eligible_at": next_eligible_dt.isoformat() if next_eligible_dt else None,
                "next_eligible_text": cls._format_reset_delta(next_eligible_dt, now) if next_eligible_dt else None,
                "reset_schedule": reset_schedule,
                "limits_verified": bool(limits.get("limits_verified", False)),
                "limits": {
                    "requests_per_minute": limits.get("requests_per_minute"),
                    "requests_per_day": limits.get("requests_per_day"),
                    "tokens_per_minute": limits.get("tokens_per_minute"),
                    "tokens_per_day": limits.get("tokens_per_day"),
                    "neurons_per_day": limits.get("neurons_per_day"),
                    "max_concurrency": limits.get("max_concurrency"),
                },
                "measured_usage": {
                    "calls_today": calls_today,
                    "tokens_today": int(tokens_today),
                    "neurons_today": neurons_today,
                    "reserved_tokens": int(reserved_tokens),
                },
                "rate_limit_headers": cls.get_provider_rate_limit_headers(pid),
                "model_restrictions": model_restrictions,
            })

        return results

    @classmethod
    def get_student_usage_summary(cls, session: Session, student_id: int) -> Dict[str, Any]:
        """Unified usage summary delegating to get_student_quota_snapshot for consistent
        effective limits and dispatch-based accounting across all endpoints.
        """
        from app.services.ai.router import AIRouter
        from app.services.ai.health_tracker import AIHealthTracker
        from app.services.ai.providers.registry import ProviderRegistry

        snap = cls.get_student_quota_snapshot(session, student_id)
        now = datetime.now(timezone.utc)
        reset_timestamp = (
            datetime.fromisoformat(snap["next_available_at"])
            if snap.get("next_available_at")
            else (now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
        )
        mode = AIRouter.get_execution_mode().value

        providers_list = []
        for pid in ("gemini", "groq", "openrouter", "cloudflare", "mock"):
            prov = ProviderRegistry.get(pid)
            is_cfg = prov.is_configured() if prov else False
            h_info = AIHealthTracker.get_info(pid)
            providers_list.append({
                "provider_id": pid,
                "status": h_info.status.value,
                "is_configured": is_cfg,
                "cooldown_until": h_info.cooldown_until,
                "consecutive_failures": h_info.consecutive_failures,
            })

        return {
            "execution_mode": mode,
            "hourly_operations_used": snap["hourly_used"],
            "hourly_operations_limit": snap["hourly_limit"],
            "hourly_operations_remaining": snap["hourly_remaining"],
            "daily_operations_used": snap["daily_ops_used"],
            "daily_operations_limit": snap["daily_ops_limit"],
            "daily_operations_remaining": snap["daily_ops_remaining"],
            "daily_tokens_used": snap["daily_tokens_used"],
            "daily_tokens_limit": snap["daily_token_limit"],
            "daily_tokens_remaining": snap["daily_tokens_remaining"],
            "reset_timestamp": reset_timestamp,
            "providers": providers_list,
        }

    @classmethod
    def get_student_operations(
        cls,
        session: Session,
        student_id: int,
        limit: int = 20,
        offset: int = 0,
        task: Optional[str] = None
    ) -> Tuple[int, Any]:
        query = select(AIOperation).where(AIOperation.student_id == student_id)
        if task:
            query = query.where(AIOperation.task_category == task)

        total = session.exec(select(func.count()).select_from(query.subquery())).one()
        items = session.exec(query.order_by(AIOperation.created_at.desc()).offset(offset).limit(limit)).all()
        return total, items
