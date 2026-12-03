# System Architecture

## 1. High-Level Design
The platform is a local-first modular monolith structured around a persistent `Course -> Unit -> Topic` curriculum hierarchy:
- **Frontend (`frontend/src/`):** React 19 + TypeScript + Vite + Tailwind CSS + TanStack React Query + Zustand. Uses locally hosted fonts (`Figtree`, `Source Serif 4`, `JetBrains Mono`) and locally bundled KaTeX for offline-capable mathematical rendering (`MathText`, `RichAcademicContent`).
- **Backend (`backend/app/`):** FastAPI + SQLModel + Pydantic v2 + Alembic migrations.
- **Database:** SQLite (`backend/study.db` by default via `resolve_database_url()` in `backend/app/core/config.py`).

## 2. Core Backend Modules (`backend/app/`)
- `core/`: Configuration (`config.py`), database engine (`database.py`), security/JWT helpers.
- `models/`: `Student`, `Subject`, `Unit`, `Topic`, `LearningSession`, `StudyGuide`, `StudyGuideSection`, `GenerationJob`, `VisualRevision`, `Test`, `Question`, `ExamAttempt`, `EvaluationResult`, `Mistake`, `PYQPaper`, `PYQQuestion`, `AIOperation`, `AIProviderCall`, `AIQuotaReservation`.
- `routers/`: REST APIs mounted under `/api` (`auth`, `subjects`, `learn`, `notes`, `tests`, `mistakes`, `revision`, `ai`, `dashboard`, `visual_revision`, `pyq`, `study_guides`) plus `/api/health`, `/api/system/ai-status`, `/api/system/ai-quota`.
- `services/`: Business logic (`study_guide_service.py`, `question_generator_service.py`, `semantic_question_validator.py`, `evaluation_service.py`, `visual_revision_service.py`, `pyq_service.py`, `learning_service.py`, `notes_service.py`) and the AI execution layer (`services/ai/`).

## 3. Unit-First Student Workflow
The UI (`SubjectWorkspacePage` + `MultiScopeStudio`) organizes each course into six sections: **Overview**, **Learn**, **Notes**, **Revision**, **Practice**, and **Exam Resources**. Unit-first generation (`StudyGuideService`) batches topics into bounded sections, commits each completed section progressively, and supports `paused_quota` resume without re-running completed sections.
