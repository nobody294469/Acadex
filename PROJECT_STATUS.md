# Project Status

**Current State:** Controlled Local / Personal V1 (`v1.0.0-rc.1`) — Not production-deployed.  
**Last Updated:** 2026-12-03

## Verified Baseline
- **Backend Tests:** `383 passed` offline (`pytest backend/tests -q`, zero external AI inference).
- **Frontend Build:** `oxlint` (`0 warnings, 0 errors`), `tsc -b`, `vite build` passing.
- **Database:** SQLite (`backend/study.db`), Alembic head `0012_unified_exam_resources` (fresh DB migration verified `0001` → `0012`).
- **Active Live Profile:** `restricted_multi_provider_live` (`AI_MODE=restricted_dev_live`, `AI_FREE_ONLY=true`, `AI_MAX_RETRIES=0`, `30` ops/hr, `100` ops/day, `250,000` tokens/day, `1` concurrent op) with `gemini-3.5-flash-lite` primary, `groq:openai/gpt-oss-120b` secondary (non-CMOS `algorithms`/`mathematics`/`computer_science` + validation), `openrouter:nvidia/nemotron-3-ultra-550b-a55b:free` async-only specialist, and `CLOUDFLARE_ENABLED=false`. Rollback profiles: `restricted_dev_live` (Gemini-only) and `safe_mock`.

## Implemented & Verified Modules
- **Course & Syllabus Ingestion:** Text, PDF, DOCX extraction, editable `Unit -> Topic` hierarchy.
- **Learn & Notes:** Unit-first (`MultiScopeStudio`) and single-topic (`TopicLearnWorkspace`, `TopicNotesWorkspace`) generation with progressive saving, pause/resume, inline editing, and KaTeX math rendering.
- **Visual Revision:** Single-unit/topic visual sheets with print/PDF export.
- **Practice & Evaluation:** Unit & whole-syllabus exams, `(unit_id, is_numerical)` batching, batched semantic validation (`validate_batch`), autosave timer, deterministic MCQ/numerical grading, and rubric-based subjective grading.
- **Exam Resources (PYQs):** Deterministic-first + bounded AI extraction, topic mapping, frequency analytics, and bulk suggested answers.

## Open Limitations & Next Milestones
- **Phase 12C.1 Corrective Recovery Complete (Offline Verified):** Resolved silent `safe_mock` override in `scripts/start_local_v1.ps1`, syllabus topic splitting/wrapping (`syllabus_preprocessor.py` + `CreateSubjectSyllabusPage.tsx`), mock fixture contamination (Greedy vs DP, Raspberry Pi placeholders, LPC2148 vs Master Theorem), visual scope coherence validation, assessment integrity & anti-manipulation prompt isolation (`evaluate_answers.py` + `evaluation_service.py` + `MockLLMClient`), `TopicProgress` mock-evaluation isolation, and `ExamResultsView` / `ExamWorkspace` academic typography & collapsible review.
- **Pending Live Verification:** Bounded live acceptance plan for `restricted_multi_provider_live` (without executing external inference during Phase 12C.1) and live prompt-injection resilience verification.
- Repository is anchored at the initial private GitHub baseline (`baseline-2026-12-03`), pending final project name and license confirmation.
