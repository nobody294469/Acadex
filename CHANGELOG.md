# Changelog

All notable engineering milestones leading up to the initial private repository preparation.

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
