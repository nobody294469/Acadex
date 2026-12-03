# Roadmap (Verified vs. Planned)

## 1. Completed & Verified Locally (`V1`)
- Syllabus ingestion, editing, and confirmation (`Course -> Unit -> Topic`).
- Unit-first and single-topic Learn & Notes workspaces with local KaTeX rendering and Academic Text Size (`16px`–`22px`).
- Single-unit/topic Visual Revision with print/PDF export.
- Practice Examination generation, batched semantic validation, autosave timer, grading, and mistake analysis.
- Exam Resources (PYQs) extraction, mapping, analytics, and suggested answers.
- Strict free-only AI routing, dispatch-based quota accounting, and startup concurrency recovery.

## 2. Planned / Future Work
- **Multi-Provider Capacity & Quota Expansion (Phase 12B.1 Foundation Complete / 12B.2 Evaluation Pending):** Implemented `OpenAICompatibleProvider`, disabled-by-default `CloudflareProvider` (`10,000 Neurons/day`, ZDR), unified dispatch-based quota reporting, per-provider/model/neuron accounting, and `PrivacyClassification` guards (excluding Mistral API after verifying Free mode excludes API usage, and marking deprecated Groq Llama 3.3/3.1 models). Next: bounded synthetic Phase 12B.2 evaluation of active Groq, Cloudflare Workers Free, and OpenRouter `:free` candidates.
- **Prompt & Pedagogical Depth Evaluation:** Refine `STUDY_GUIDE_SYSTEM_PROMPT` (`v1.0`) to improve worked numerical/coding examples and omit `formulas`/`examples` on purely descriptive topics.
- **Source-Grounded Learning (V2):** Ground explanations, notes, and exam questions in student-uploaded textbooks, lecture slides, and professor handouts with citation anchoring.
- **Production Hardening:** PostgreSQL migration testing, rate-limit observability, and multi-user deployment security review (not started).
