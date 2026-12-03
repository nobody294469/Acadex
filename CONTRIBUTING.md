# Contributing Guidelines

## 1. Development Workflow
1. Copy `.env.example` to `.env` and keep `AI_MODE=mock` for offline development.
2. Initialize a fresh local database with `alembic upgrade head` inside `backend/`.
3. Make focused, minimal changes that preserve existing educational safeguards and data models.

## 2. Required Verification Before Committing
Run all checks offline (zero external AI inference):
```powershell
# Backend
.\backend\.venv\Scripts\python.exe -m pytest backend/tests -q

# Frontend
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

## 3. Secret & Privacy Hygiene
Before staging or pushing any commit:
- Run `git status` and verify no `.env`, `*.db*`, `uploads/`, `backups/`, `scratch/`, `evaluation_materials/`, or personal screenshots are staged.
- Never embed real API keys, tokens, passwords, or personal student records in code, tests, fixtures, or documentation.
