# Security & Privacy Policy

## 1. Local Data & Credential Boundaries
- **Secrets Never Committed:** `.env`, `.env.*` (except sanitized `.env.example` templates), API keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`), and `SECRET_KEY` must never be committed to version control.
- **Server-Side Only:** Provider API keys are loaded strictly in the backend Python process and are never exposed to the frontend bundle or API responses.
- **Student Data Excluded:** Local SQLite databases (`*.db`, `*.db-wal`, `*.db-shm`, `*.bak*`), uploaded files (`uploads/`), local backups (`backups/`), evaluation artifacts, and QA screenshots are excluded via `.gitignore`.
- **Production Secret Guard:** `backend/app/core/config.py` rejects default or placeholder `SECRET_KEY` values when `ENVIRONMENT=production`.

## 2. Strict Free-Only AI Safeguards
- `AI_FREE_ONLY=true` restricts live routing to verified free-tier models in `ModelRegistry`.
- `AI_MODE=restricted_dev_live` and `AI_MODE=live` never silently fall back to `mock` mode.
- Local quota ceilings (`HOURLY_GENERATION_LIMIT_PER_STUDENT`, `DAILY_GENERATION_LIMIT_PER_STUDENT`, `DAILY_TOKEN_LIMIT_PER_STUDENT`, `MAX_CONCURRENT_OPS_PER_STUDENT`) enforce application-side bounds and recover stale `in_progress` operations safely on startup without erasing genuine provider consumption.

## 3. Reporting Security Issues
Because this repository is currently maintained as a private local-first project, do not open public issues containing API keys, database dumps, or student records. Rotate any accidentally exposed key immediately before rewriting or publishing history.
