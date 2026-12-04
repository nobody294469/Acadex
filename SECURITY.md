# Security & Privacy Policy — Acadex

## 1. Local Data & Credential Boundaries
- **Secrets Never Committed:** `.env`, `.env.*` (except sanitized `.env.example` templates), API keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`), and `SECRET_KEY` must never be committed to version control.
- **Server-Side Only:** Provider API keys are loaded strictly in the backend Python process and are never exposed to the frontend bundle or API responses.
- **Student Data Excluded:** Local SQLite databases (`*.db`, `*.db-wal`, `*.db-shm`, `*.bak*`), uploaded files (`uploads/`), local backups (`backups/`), evaluation artifacts, and QA screenshots are excluded via `.gitignore`.
- **Storage Path & Ownership Isolation:** `LocalStorageBackend` enforces `.resolve().is_relative_to(...)` path checks on uploads, reads, and deletions; API routes enforce authenticated `student_id` ownership isolation across courses, study materials, assessments, and assistant conversations.
- **Prompt Injection Boundaries:** Uploaded lecture excerpts are delimited as untrusted reference content, and claimed citations are deterministically validated against retrieved passage IDs.
- **Production Secret Guard:** `backend/app/core/config.py` rejects default or placeholder `SECRET_KEY` values when `ENVIRONMENT=production`.

## 2. Strict Free-Only AI Safeguards
- `AI_FREE_ONLY=true` restricts live routing to verified free-tier models in `ModelRegistry`.
- `AI_MODE=restricted_dev_live` and `AI_MODE=live` never silently fall back to `mock` mode.
- Local quota ceilings (`HOURLY_GENERATION_LIMIT_PER_STUDENT`, `DAILY_GENERATION_LIMIT_PER_STUDENT`, `DAILY_TOKEN_LIMIT_PER_STUDENT`, `MAX_CONCURRENT_OPS_PER_STUDENT`) enforce application-side bounds and recover stale `in_progress` operations safely on startup without erasing genuine provider consumption.

## 3. Scope & Responsible Disclosure
Acadex is currently built and verified as a **local-first personal academic workspace** and is not yet hardened for public multi-tenant hosting. Never commit API keys, `.env` files, database dumps, or personal student documents; rotate any accidentally exposed credential immediately.
