# Changelog

All notable engineering milestones leading up to the initial private repository preparation.

## [Unreleased — feature/free-ai-expansion]
### Added
- Added `AI_OPERATING_PROFILE` (`safe_mock`, `restricted_dev_live`, `restricted_multi_provider_live`), `ModelInfo.allowed_domains` allowlist enforcement, controlled 1-hop alternate-provider fallback (`max_calls=2` with `AI_MAX_RETRIES=0` per provider), and bounded `>=2500` output-token headroom for async-only OpenRouter reasoning models.
- Updated `conftest.py` to isolate `pytest` from live `.env` profiles and surfaced `operating_profile`, `is_async_only`, and `next_eligible_text` in the compact `AI Mode & Local Quota` popover.
- Provider-specific quota telemetry (`DEFAULT_PROVIDER_LIMITS`, `MODEL_SPECIFIC_LIMITS`, `00_00_utc` reset window, `x-ratelimit-*` header capture, and `AIQuotaManager.get_providers_quota_telemetry`) plus compact per-provider breakdown in the UI `AI Mode & Local Quota` popover.
- `PrivacyClassification` routing foundation separating data-retention and model-training policies and requiring explicit consent for user-provided/private material.

### Fixed
- **Phase 12C.3 Live Acceptance Corrections & Academic Quality:**
  - Fixed `delete_subject` (`subject_service.py`) to cascade cleanly across `StudyGuideSection`, `Test`/`Question`/`ExamAttempt`/`EvaluationResult`/`Mistake`, `RevisionSession`, `LearningSession`, and `PYQPaper` while detaching `AIOperation.subject_id` to preserve quota history.
  - Fixed `syllabus_service.py` to merge deterministic `seg.supplementary_sections` (Objectives, Outcomes, Textbooks, References, Tutorials) with LLM-extracted sections instead of skipping them when `Prerequisites` is present, and deduplicated redundant paradigm headers (`Greedy Method` + `General strategy`) + split paired problems (`Closest-Pair and Convex-Hull Problems`).
  - Refined `study_guide_service.py` Knapsack validation to allow legitimate Greedy vs. DP comparisons while still rejecting DP-only teaching in Greedy units, updated `STUDY_GUIDE_SYSTEM_PROMPT` (`v1.2`) for tutor-style structured Learn and concise exam-oriented Notes, and added actionable `503 UNAVAILABLE` recovery messages.
  - Fixed `AIQuotaManager.get_student_quota_snapshot` concurrency double-counting (`max(active_ops_count, active_res_count)` instead of summing), and raised `compute_visual_output_budget` (`visual_revision_service.py`) to prevent `VisualRevisionContent` JSON truncation.
  - Added `UNIT`-grouped unnumbered Question Bank extraction in `pyq_choice_parser.py` (extracting all 46 questions from `ESD_question_bank.docx`), auto-inferred `teacher_question_bank`, marked 0-question extractions as `no_questions_extracted`, and blocked confirming 0-question resources (`409 Conflict`).
- **Phase 12C.1 Personal Acceptance Recovery, Academic Quality & Assessment Integrity:**
  - Fixed `scripts/start_local_v1.ps1` silent `safe_mock` override when `.env` specifies a live profile, added `restricted_multi_provider_live` profile support, and ensured `/api/system/ai-status` reports `safe_mock` when `AI_MODE=mock`.
  - Improved `syllabus_preprocessor.py` and `syllabus_service.py` to split `Category: a, b, c` and semicolon-delimited items into distinct teachable topics, strip trailing sentence punctuation, and render wrapping multi-line topic editors with `Combined topic` / `Fragment?` badges in `CreateSubjectSyllabusPage.tsx`.
  - Eliminated mock fixture contamination across `MockLLMClient` and `visual_revision_fixtures.py` (Greedy vs DP separation, no `[Mock Placeholder]` filler for Raspberry Pi/arbitrary topics, no Master Theorem under LPC2148, and no identical reference-answer templates).
  - Enforced visual scope coherence (`validate_visual_revision_content`) and improved `recommend_visual_format_deterministic` so microcontroller/peripheral units do not default to `formula_sheet`.
  - Hardened `evaluate_answers.py` with untrusted student input markers, `evaluation_service.py` with criterion-max bounds, feedback-contradiction checks, and `TopicProgress` isolation for Demo Mode evaluations, and `MockLLMClient` against grading-manipulation pleas and irrelevant answers.
  - Upgraded `ExamResultsView.tsx` and `ExamWorkspace.tsx` with `ProvenanceBadge`, collapsible question cards, jump navigation, and consistent `--ep-prose-size` academic typography.
- Unified `AIQuotaManager.get_student_usage_summary` (`/api/ai/usage/summary`) with `get_student_quota_snapshot` (`/api/system/ai-quota`) so both use effective runtime limits and dispatch-based accounting.
- Fixed `GeminiProvider` `additionalProperties` schema compatibility (using JSON mode + schema-in-`system_instruction` + strict Pydantic validation), `AIExecutionController.execute_text` `timeout_seconds` kwarg forwarding, and `OpenAICompatibleProvider` `reasoning_content` truncation diagnostics.
- Corrected provider lifecycle metadata: marked Groq `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` (Aug 16, 2026), and `meta-llama/llama-4-scout-17b-16e-instruct` (July 17, 2026) deprecated; excluded Mistral from free API routing; added `cmos_circuits`/`digital_electronics` domain restrictions to `openai/gpt-oss-20b` and `qwen/qwen3.8-27b`.

## [v1.0.0-rc.1] — Local V1 & Repository Preparation
### Added
- Unit-first `MultiScopeStudio` for Learn and Notes with progressive section persistence, pause/resume, and saved-resource reuse.
- Claude-inspired editorial UI (`Figtree`, `Source Serif 4`, `JetBrains Mono`, local KaTeX) with Light/Dark/System themes, color presets, and live Academic Text Size (`16px`–`22px`).
- Batched Practice examination generation (`(unit_id, is_numerical)`) and batched independent semantic validation (`SemanticQuestionValidator.validate_batch`).
- Persistent parent-job budget rehydration across generation, validation, evaluation, and PYQ extraction/answers.
- Consolidated repository documentation (`README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `PROJECT_STATUS.md`, `docs/*.md`), local-only archive (`_local_archive/`), and initial private GitHub baseline (`baseline-2026-12-03`).

### Fixed
- Dispatch-based live quota accounting excluding `mock` ops and pre-dispatch rejections while counting post-dispatch failures and `uncertain_consumed` calls.
- Concurrency self-blocking under `MAX_CONCURRENT_OPS_PER_STUDENT=1` (`exclude_operation_id` in `AIQuotaManager.reserve_quota`, post-reservation `total_calls` increment, and startup stale-operation recovery).
- Single-provider `QUESTION_VALIDATION` fallback when `exclude_models` would exclude the sole enabled model (`gemini-3.5-flash-lite`), plus `try/except` finalization in `AIExecutionController`.
- `MultiScopeStudio` active-unit synchronization by `unit_ids` and truthful `ProvenanceBadge` states (`Pending`, `Paused · 0 content`, `Failed`, `Mixed Sources`).
- Academic Text Size propagation across `TopicLearnWorkspace`, `TopicNotesWorkspace`, and `RichAcademicContent`, plus bare LaTeX formula rendering via `mathMode="formula"`.
