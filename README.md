# Academic Study & Exam-Prep Platform (Working Title: ExamPrepAI)

> **Status:** Controlled local/personal V1 (`v1.0.0-rc.1`) — not certified for public multi-tenant production deployment.  
> **License:** Pending final project name and license selection.

A local-first, syllabus-anchored study and exam-preparation platform built around a persistent `Course -> Unit -> Topic` curriculum hierarchy.

## Quick Start

```powershell
# 1. Configure environment (keep AI_MODE=mock for offline dev/testing)
Copy-Item .env.example .env

# 2. Initialize backend & fresh SQLite database
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head

# 3. Install frontend dependencies
cd ..\frontend
npm install

# 4. Start locally (Safe Mock or Restricted Free Live AI)
cd ..
.\scripts\start_local_v1.ps1 -Profile safe_mock
# Or with free-tier live AI:
.\scripts\start_local_v1.ps1 -Profile restricted_multi_provider_live

# Backup SQLite safely while running, or stop cleanly:
.\scripts\backup_study_db.ps1
.\scripts\stop_local_v1.ps1
```

## Documentation

- [docs/FEATURES.md](docs/FEATURES.md) — Verified capabilities and known limitations
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Frontend/backend stack and unit-first workflow
- [docs/AI_INFRASTRUCTURE.md](docs/AI_INFRASTRUCTURE.md) — Strict free-only AI policy, operating modes, and quota/lifecycle safeguards
- [docs/SETUP.md](docs/SETUP.md) — Prerequisites, installation, and local operating profiles
- [docs/DATABASE.md](docs/DATABASE.md) — SQLite path resolution and Alembic migrations (`0001`–`0015`)
- [docs/TESTING.md](docs/TESTING.md) — Offline backend (`pytest`) and frontend (`oxlint`, `tsc`, `vite build`) checks
- [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) — Online SQLite backup and restore procedure
- [docs/ROADMAP.md](docs/ROADMAP.md) — Completed V1 scope and planned future milestones
- [PROJECT_STATUS.md](PROJECT_STATUS.md) · [CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md)
