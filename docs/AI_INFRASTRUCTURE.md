# AI Infrastructure, Policy & Safeguards

## 1. Strict Free-Only Policy
- `AI_FREE_ONLY=true` restricts live routing strictly to models with `published_free_tier=True` in `ModelRegistry` (`backend/app/services/ai/model_registry.py`).
- No paid models, billing activation, or unknown-cost fallbacks are permitted.
- Live modes (`restricted_dev_live`, `live`) **never** silently fall back to `mock` mode.

## 2. Execution Modes (`AI_MODE`)
- `mock`: Deterministic `MockAcademicEngine` for offline development, UI demos, and automated tests (`₹0`, zero network calls).
- `restricted_dev_live`: Controlled localhost personal live testing with task-specific authorization (`RESTRICTED_DEV_AUTHORIZED_TASKS`), `AI_MAX_RETRIES=0`, and `AI_FREE_ONLY=true`. Supports `AI_OPERATING_PROFILE=restricted_dev_live` (Gemini-only `12` ops/hr, `35` ops/day, `80,000` tokens/day, `1` concurrent op) or `AI_OPERATING_PROFILE=restricted_multi_provider_live` (`30` ops/hr, `100` ops/day, `250,000` tokens/day, `1` concurrent op, at most 1 alternate-provider fallback). Whole-course multi-unit study guides and multi-unit visual revision packs remain blocked in this mode.
- `live`: Full live mode (requires production qualification and secure `SECRET_KEY`).
- `unavailable`: Disables generation while keeping all saved resources accessible.

## 3. Provider Evaluation & Model-Specific Restrictions
- **Primary Active Live Provider:** Google Gemini (`gemini-3.5-flash-lite`) — authorized across `RESTRICTED_DEV_AUTHORIZED_TASKS`.
- **Groq (`openai/gpt-oss-120b`):** Disabled by default (`GROQ_ENABLED=false`). Domain-restricted in `ModelRegistry` against `CMOS_CIRCUITS`, `DIGITAL_ELECTRONICS`, and `UNKNOWN` domains on high-risk/critical tasks due to observed circuit-analysis errors during evaluation. Newer Groq candidates (`llama-3.3-70b-versatile`, `llama-4-scout`, `qwen3.8-27b`) are queued for bounded synthetic evaluation.
- **OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`):** Disabled by default (`OPENROUTER_ENABLED=false`). Subject to higher observed latency (`max_observed_latency_ms = 75773.4`) and a `50 RPD` free-tier cap at `$0` credits.
- **Phase 12A/12B.1 Provider Research Corrections & Foundation (Disabled by Default):**
  - **Groq Lifecycle & Phase 12B.2A/2B Screening:** `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` (Aug 16, 2026), and `meta-llama/llama-4-scout-17b-16e-instruct` (July 17, 2026) are marked `is_deprecated=True`. Targeted evaluation confirmed `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, and `qwen/qwen3.8-27b` all invert 2-input CMOS NOR topology (`restricted_domains=["cmos_circuits", "digital_electronics"]` enforced on all three); `gpt-oss-120b` and `qwen/qwen3.8-27b` performed strongly on non-CMOS Algorithms, RTOS, Mathematics, and Validation within Groq's `8,000 TPM` window.
  - **OpenRouter (`nvidia/nemotron-3-ultra-550b-a55b:free`):** Async-only (`~20–39s` latency, `50 RPD` at `$0`), requires `max_tokens >= 2500` for reasoning+JSON; accurately caught CMOS NOR inversion in `QUESTION_VALIDATION`.
  - **Cloudflare Workers AI (`CLOUDFLARE_ENABLED=false`):** Implemented via `OpenAICompatibleProvider` + `CloudflareProvider` (`10,000 Neurons/day` free pool resetting `00:00 UTC`, Zero Data Retention / No Training). Workers Paid-only models (`requires_paid_plan=True`, HTTP `403` / error `5035`) are fail-closed under `AI_FREE_ONLY=true`. `@cf/google/gemma-4-26b-a4b-it` and `@cf/zai-org/glm-4.7-flash` are currently classified **Structured-output incompatible** (empty `message.content` with `reasoning_content` exhausting `max_tokens`).
  - **Mistral La Plateforme:** Excluded from free API providers — current Mistral billing documentation confirms Free mode covers Vibe & Studio only and **does not include free API usage**.
  - **SambaNova & NVIDIA NIM:** Extension points prepared via `OpenAICompatibleProvider`; not activated in Phase 12B.1.
  - **Privacy-Aware Routing Foundation:** `PrivacyClassification` (`synthetic_evaluation`, `general_public_academic`, `user_provided_academic`, `private_restricted`) separates retention from training policies and requires `source_consent_granted=True` plus `no_training` policy compatibility before private source material can be routed.

## 4. Lifecycle, Quota & Exam Validation Safeguards
- **Operation Lifecycle (`AIExecutionController`):** Pre-flight `check_student_quota` + `context.can_call()` → candidate resolution → `AIOperation(status="in_progress")` → atomic `AIQuotaManager.reserve_quota(..., exclude_operation_id=...)` → provider dispatch → token reconciliation / reservation release → finalization (`completed` / `failed` / `uncertain_consumed`).
- **Dispatch-Based Quota Accounting:** Pre-dispatch rejections (`actual_calls_count == 0`, `unknown_tokens_count == 0`) and `mock` operations do not consume live allowances; post-dispatch failures and `uncertain_consumed` calls are counted.
- **Stale Recovery:** `cleanup_stale_in_progress_operations` runs on FastAPI startup (`lifespan`) and during reservation checks (`> 5m` stale) to release stuck concurrency slots without erasing dispatched consumption.
- **Examination Validation:** `QuestionGeneratorService` groups slots by `(unit_id, is_numerical)` (`MAX_BATCH_SIZE=5`) and runs `SemanticQuestionValidator.validate_batch` (`QUESTION_VALIDATION`) under a shared parent `AIOperationContext` (`max_calls`, `max_tokens`). In single-provider mode, `excluded_model_fallback_single_provider=True` is recorded truthfully rather than claiming cross-model independence.
