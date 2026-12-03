# Project Status

**Current State:** Controlled Local / Personal V1 (`v1.0.0-rc.1`) — Not production-deployed.  
**Last Updated:** 2026-12-03

## Verified Baseline
- **Backend Tests:** `344 passed` offline (`pytest backend/tests -q`, zero external AI inference).
- **Frontend Build:** `oxlint` (`0 warnings, 0 errors`), `tsc --noEmit`, `vite build` passing.
- **Database:** SQLite (`backend/study.db`), Alembic head `0012_unified_exam_resources` (fresh DB migration verified `0001` → `0012`).
- **Active Live Profile (When Enabled):** `restricted_dev_live` using `gemini-3.5-flash-lite` with `AI_FREE_ONLY=true`, `GROQ_ENABLED=False`, `OPENROUTER_ENABLED=False`, `12` ops/hr, `35` ops/day, `80,000` tokens/day, `1` concurrent op, `AI_MAX_RETRIES=0`.

## Implemented & Verified Modules
- **Course & Syllabus Ingestion:** Text, PDF, DOCX extraction, editable `Unit -> Topic` hierarchy.
- **Learn & Notes:** Unit-first (`MultiScopeStudio`) and single-topic (`TopicLearnWorkspace`, `TopicNotesWorkspace`) generation with progressive saving, pause/resume, inline editing, and KaTeX math rendering.
- **Visual Revision:** Single-unit/topic visual sheets with print/PDF export.
- **Practice & Evaluation:** Unit & whole-syllabus exams, `(unit_id, is_numerical)` batching, batched semantic validation (`validate_batch`), autosave timer, deterministic MCQ/numerical grading, and rubric-based subjective grading.
- **Exam Resources (PYQs):** Deterministic-first + bounded AI extraction, topic mapping, frequency analytics, and bulk suggested answers.

## Open Limitations & Next Milestones
- Multi-provider quota & adapter foundation (`OpenAICompatibleProvider`, disabled-by-default `CloudflareProvider` with Neuron accounting, unified usage summary, and `PrivacyClassification` routing guards) is implemented on `feature/free-ai-expansion` (Phase 12B.1; pending bounded synthetic Phase 12B.2 evaluation before activating new providers).
- Prompt tuning for richer worked examples and descriptive-topic formula omission is pending evaluation.
- Repository is anchored at the initial private GitHub baseline (`baseline-2026-12-03`), pending final project name and license confirmation.
