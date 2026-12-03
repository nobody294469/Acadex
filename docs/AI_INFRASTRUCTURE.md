# AI Infrastructure, Policy & Safeguards

## 1. Strict Free-Only Policy
- `AI_FREE_ONLY=true` restricts live routing strictly to models with `published_free_tier=True` in `ModelRegistry` (`backend/app/services/ai/model_registry.py`).
- No paid models, billing activation, or unknown-cost fallbacks are permitted.
- Live modes (`restricted_dev_live`, `live`) **never** silently fall back to `mock` mode.

## 2. Execution Modes (`AI_MODE`)
- `mock`: Deterministic `MockAcademicEngine` for offline development, UI demos, and automated tests (`₹0`, zero network calls).
- `restricted_dev_live`: Controlled localhost personal live testing with task-specific authorization (`RESTRICTED_DEV_AUTHORIZED_TASKS`), `AI_MAX_RETRIES=0`, and per-student local safety ceilings (`12` ops/hr, `35` ops/day, `80,000` tokens/day, `1` concurrent op). Whole-course multi-unit study guides and multi-unit visual revision packs remain blocked in this mode.
- `live`: Full live mode (requires production qualification and secure `SECRET_KEY`).
- `unavailable`: Disables generation while keeping all saved resources accessible.

## 3. Provider Evaluation & Model-Specific Restrictions
- **Primary Active Live Provider:** Google Gemini (`gemini-3.5-flash-lite`) — authorized across `RESTRICTED_DEV_AUTHORIZED_TASKS`.
- **Groq (`openai/gpt-oss-120b`):** Disabled by default (`GROQ_ENABLED=false`). Domain-restricted in `ModelRegistry` against `CMOS_CIRCUITS`, `DIGITAL_ELECTRONICS`, and `UNKNOWN` domains on high-risk/critical tasks due to observed circuit-analysis errors during evaluation.
- **OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`):** Disabled by default (`OPENROUTER_ENABLED=false`). Subject to higher observed latency (`max_observed_latency_ms = 75773.4`) and reliability constraints.

## 4. Lifecycle, Quota & Exam Validation Safeguards
- **Operation Lifecycle (`AIExecutionController`):** Pre-flight `check_student_quota` + `context.can_call()` → candidate resolution → `AIOperation(status="in_progress")` → atomic `AIQuotaManager.reserve_quota(..., exclude_operation_id=...)` → provider dispatch → token reconciliation / reservation release → finalization (`completed` / `failed` / `uncertain_consumed`).
- **Dispatch-Based Quota Accounting:** Pre-dispatch rejections (`actual_calls_count == 0`, `unknown_tokens_count == 0`) and `mock` operations do not consume live allowances; post-dispatch failures and `uncertain_consumed` calls are counted.
- **Stale Recovery:** `cleanup_stale_in_progress_operations` runs on FastAPI startup (`lifespan`) and during reservation checks (`> 5m` stale) to release stuck concurrency slots without erasing dispatched consumption.
- **Examination Validation:** `QuestionGeneratorService` groups slots by `(unit_id, is_numerical)` (`MAX_BATCH_SIZE=5`) and runs `SemanticQuestionValidator.validate_batch` (`QUESTION_VALIDATION`) under a shared parent `AIOperationContext` (`max_calls`, `max_tokens`). In single-provider mode, `excluded_model_fallback_single_provider=True` is recorded truthfully rather than claiming cross-model independence.
