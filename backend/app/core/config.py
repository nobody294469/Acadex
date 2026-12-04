import os
import re
from pathlib import Path
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "study.db"
DEFAULT_DATABASE_URL = f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

DEFAULT_DEV_SECRET = "study-platform-dev-secret-key-local-only-minimum-32-chars"

INSECURE_DEFAULT_SECRETS = {
    DEFAULT_DEV_SECRET,
    "insecure-secret-key-change-in-production-study-platform",
    "replace-with-a-secure-random-secret-key-in-production",
    "your-secret-key-change-in-production-long-random-string",
    "changeme",
    "secret",
    "secret-key",
    "password",
    "admin",
}


def resolve_database_url(url: str | None) -> str:
    """Deterministically resolves database URLs.

    If a relative SQLite path is given (e.g. 'sqlite:///./study.db' or 'sqlite:///study.db'),
    it is resolved to an absolute path anchored to BACKEND_DIR so that database access is
    identical regardless of current working directory.
    Explicit absolute SQLite paths, in-memory databases, and PostgreSQL URLs are preserved.
    """
    if not url or not url.strip():
        return DEFAULT_DATABASE_URL

    trimmed = url.strip()
    if trimmed.startswith("sqlite:///") and not trimmed.startswith("sqlite:///:memory:"):
        raw_path = trimmed[len("sqlite:///"):]
        p = Path(raw_path)
        # Check if already absolute (POSIX root '/' or Windows drive 'C:')
        is_absolute = p.is_absolute() or (len(raw_path) > 1 and raw_path[1] == ":")
        if not is_absolute:
            resolved_path = (BACKEND_DIR / p).resolve()
            return f"sqlite:///{resolved_path.as_posix()}"

    if trimmed.startswith("postgres://"):
        return "postgresql+psycopg://" + trimmed[len("postgres://"):]
    if trimmed.startswith("postgresql://") and "+psycopg" not in trimmed.split("://", 1)[0]:
        return "postgresql+psycopg://" + trimmed[len("postgresql://"):]
    return trimmed


class Settings(BaseSettings):
    PROJECT_NAME: str = "Acadex"
    ENVIRONMENT: str = "development"  # development, testing, production
    DEPLOYMENT_MODE: str = "personal_local"  # personal_local, hosted_beta
    API_V1_STR: str = "/api"
    SECRET_KEY: str = "study-platform-dev-secret-key-local-only-minimum-32-chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # Database: default anchored absolutely to backend/study.db
    DATABASE_URL: str = DEFAULT_DATABASE_URL
    MIGRATION_DATABASE_URL: str | None = None
    SKIP_STARTUP_MIGRATIONS: bool = False
    DATABASE_SSL_MODE: str | None = None
    DATABASE_SSL_ROOT_CERT: str | None = None

    @field_validator("DATABASE_URL", mode="after")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        return resolve_database_url(v)

    @field_validator("MIGRATION_DATABASE_URL", mode="after")
    @classmethod
    def validate_migration_database_url(cls, v: str | None) -> str | None:
        return resolve_database_url(v) if (v and v.strip()) else None

    # CORS
    BACKEND_CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]

    # File Storage
    STORAGE_BACKEND: str = "local"  # local, supabase
    UPLOAD_DIR: str = str(Path(__file__).resolve().parent.parent.parent.parent / "uploads")
    SUPABASE_URL: str | None = None
    SUPABASE_SERVICE_ROLE_KEY: str | None = None
    SUPABASE_STORAGE_BUCKET: str = "acadex-materials"

    # Hosted Beta Controls & Encryption
    HOSTED_INVITE_ONLY: bool = True
    HOSTED_REGISTRATION_ENABLED: bool = True
    HOSTED_REQUIRE_AGE_18_PLUS: bool = True
    HOSTED_SHARED_AI_ENABLED: bool = False
    HOSTED_BYOK_ENABLED: bool = True
    CREDENTIAL_ENCRYPTION_KEY: str | None = None

    # Hosted Storage & AI Safety Ceilings
    HOSTED_MAX_FILE_SIZE_BYTES: int = 10 * 1024 * 1024
    HOSTED_MAX_STORAGE_BYTES_PER_STUDENT: int = 50 * 1024 * 1024
    HOSTED_MAX_GLOBAL_STORAGE_BYTES: int = 800 * 1024 * 1024
    HOSTED_PER_STUDENT_HOURLY_AI_LIMIT: int = 8
    HOSTED_PER_STUDENT_DAILY_AI_LIMIT: int = 20
    HOSTED_PER_STUDENT_DAILY_TOKEN_LIMIT: int = 40000
    HOSTED_GLOBAL_HOURLY_AI_LIMIT: int = 60
    HOSTED_GLOBAL_DAILY_AI_LIMIT: int = 300
    HOSTED_GLOBAL_DAILY_TOKEN_LIMIT: int = 600000
    HOSTED_MAX_CONCURRENT_GLOBAL: int = 2

    # AI Multi-Provider Configuration & Free-First Safety
    AI_MODE: str = "mock"  # mock, restricted_dev_live, live, unavailable
    AI_AUTHORIZATION_TIER: str = "mock"  # mock, restricted_dev, production
    AI_OPERATING_PROFILE: str = "safe_mock"  # safe_mock, restricted_dev_live, restricted_multi_provider_live
    AI_FREE_ONLY: bool = True
    AI_REQUEST_TIMEOUT_SECONDS: float = 30.0
    AI_MAX_RETRIES: int = 2
    AI_RESTRICTED_LEARN_NOTES_ONLY: bool = False

    # Gemini Provider
    GEMINI_ENABLED: bool = True
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Groq Provider
    GROQ_ENABLED: bool = False
    GROQ_API_KEY: str | None = None
    GROQ_MODEL: str = "openai/gpt-oss-120b"

    # OpenRouter Provider
    OPENROUTER_ENABLED: bool = False
    OPENROUTER_API_KEY: str | None = None
    OPENROUTER_MODEL: str = "nvidia/nemotron-3-ultra-550b-a55b:free"

    # Cloudflare Workers AI Provider (Disabled by default)
    CLOUDFLARE_ENABLED: bool = False
    CLOUDFLARE_ACCOUNT_ID: str | None = None
    CLOUDFLARE_API_TOKEN: str | None = None
    CLOUDFLARE_MODEL: str = "@cf/google/gemma-4-26b-a4b-it"

    # Rate limiting & quotas
    HOURLY_GENERATION_LIMIT_PER_STUDENT: int = 15
    DAILY_GENERATION_LIMIT_PER_STUDENT: int = 100
    DAILY_TOKEN_LIMIT_PER_STUDENT: int = 150000
    MAX_CONCURRENT_OPS_PER_STUDENT: int = 3

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        env = (self.ENVIRONMENT or "development").strip().lower()
        dep_mode = (self.DEPLOYMENT_MODE or "personal_local").strip().lower()
        secret = (self.SECRET_KEY or "").strip()
        ai_mode = (self.AI_MODE or "mock").strip().lower()

        is_insecure = (
            not secret
            or secret == DEFAULT_DEV_SECRET
            or secret.lower() in {s.lower() for s in INSECURE_DEFAULT_SECRETS}
            or "insecure" in secret.lower()
            or "replace-with" in secret.lower()
            or "change-in-production" in secret.lower()
            or "dev-secret" in secret.lower()
        )

        if dep_mode == "hosted_beta":
            if is_insecure or len(secret) < 32:
                raise ValueError("Hosted beta security failure: SECRET_KEY must be a secure random value (>= 32 chars).")
            if (self.DATABASE_URL or "").strip().lower().startswith("sqlite"):
                raise ValueError("Hosted beta configuration failure: SQLite DATABASE_URL is not allowed in hosted_beta mode; configure PostgreSQL.")
            if ai_mode == "mock":
                raise ValueError("Hosted beta configuration failure: AI_MODE='mock' is strictly forbidden in hosted_beta mode.")
            if (self.STORAGE_BACKEND or "").strip().lower() != "supabase":
                raise ValueError("Hosted beta configuration failure: STORAGE_BACKEND must be 'supabase' (persistent object storage).")
            if not (self.SUPABASE_URL and self.SUPABASE_URL.strip() and self.SUPABASE_SERVICE_ROLE_KEY and self.SUPABASE_SERVICE_ROLE_KEY.strip()):
                raise ValueError("Hosted beta configuration failure: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required.")
            if self.HOSTED_BYOK_ENABLED and not (self.CREDENTIAL_ENCRYPTION_KEY and self.CREDENTIAL_ENCRYPTION_KEY.strip()):
                raise ValueError("Hosted beta configuration failure: CREDENTIAL_ENCRYPTION_KEY is required when HOSTED_BYOK_ENABLED=true.")

        if env == "production":
            if is_insecure:
                raise ValueError(
                    "Insecure default or placeholder SECRET_KEY: SECRET_KEY must be explicitly configured with a secure, random value in production. "
                    "Default and placeholder secrets are strictly rejected in production."
                )
            if len(secret) < 32:
                raise ValueError(
                    f"Production security failure: SECRET_KEY must be at least 32 characters long for HS256 security. "
                    f"Provided key has length {len(secret)}."
                )
            if ai_mode == "live":
                has_any_key = bool(
                    (self.GEMINI_API_KEY and self.GEMINI_API_KEY.strip())
                    or (self.GROQ_API_KEY and self.GROQ_API_KEY.strip())
                    or (self.OPENROUTER_API_KEY and self.OPENROUTER_API_KEY.strip())
                )
                if not has_any_key:
                    raise ValueError(
                        "Production configuration failure: AI_MODE is set to 'live' but no AI provider credentials "
                        "(GEMINI_API_KEY, GROQ_API_KEY, or OPENROUTER_API_KEY) are configured."
                    )
        return self

    model_config = SettingsConfigDict(
        env_file=[".env", "../.env"],
        env_file_encoding="utf-8",
        extra="ignore"
    )


_custom_env_file = os.environ.get("ACADEX_ENV_FILE")
settings = Settings(_env_file=_custom_env_file) if _custom_env_file else Settings()
