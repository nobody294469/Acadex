# Roadmap (Verified vs. Planned)

## 1. Completed & Verified Locally (`V1`)
- Syllabus ingestion, editing, and confirmation (`Course -> Unit -> Topic`).
- Unit-first and single-topic Learn & Notes workspaces with local KaTeX rendering and Academic Text Size (`16px`–`22px`).
- Single-unit/topic Visual Revision with print/PDF export.
- Practice Examination generation, batched semantic validation, autosave timer, grading, and mistake analysis.
- Exam Resources (PYQs) extraction, mapping, analytics, and suggested answers.
- Strict free-only AI routing, dispatch-based quota accounting, and startup concurrency recovery.

## 2. Planned / Future Work
- **Multi-Provider Capacity & Quota Expansion (Phase 12B.3 Restricted Activation Complete):** Activated `restricted_multi_provider_live` (`gemini-3.5-flash-lite` primary, `groq:openai/gpt-oss-120b` narrowly scoped to `algorithms`/`mathematics`/`computer_science` + cross-model validation with CMOS/Digital Electronics/UNKNOWN restricted, `openrouter:nvidia/nemotron-3-ultra-550b-a55b:free` async-only numerical/validation, `CLOUDFLARE_ENABLED=false`). Next: Phase 12C personal live verification.
- **Prompt & Pedagogical Depth Evaluation (Phase 12C.1 Offline Hardening Complete):** Updated `STUDY_GUIDE_SYSTEM_PROMPT` (`v1.1`) and `QUESTION_GENERATION_SYSTEM_PROMPT` to omit complexity/formulas on descriptive topics, enforce Greedy vs DP separation, and ban generic templates; bounded live verification pending.
- **Source-Grounded Learning (V2):** Ground explanations, notes, and exam questions in student-uploaded textbooks, lecture slides, and professor handouts with citation anchoring.
- **Production Hardening:** PostgreSQL migration testing, rate-limit observability, and multi-user deployment security review (not started).
