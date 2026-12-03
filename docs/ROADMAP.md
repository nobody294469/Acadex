# Roadmap (Verified vs. Planned)

## 1. Completed & Verified Locally (`V1`)
- Syllabus ingestion, editing, and confirmation (`Course -> Unit -> Topic`).
- Unit-first and single-topic Learn & Notes workspaces with local KaTeX rendering and Academic Text Size (`16px`–`22px`).
- Single-unit/topic Visual Revision with print/PDF export.
- Practice Examination generation, batched semantic validation, autosave timer, grading, and mistake analysis.
- Exam Resources (PYQs) extraction, mapping, analytics, and suggested answers.
- Strict free-only AI routing, dispatch-based quota accounting, and startup concurrency recovery.

## 2. Planned / Future Work
- **Multi-Provider Live Qualification:** Re-evaluate and safely enable Groq (`openai/gpt-oss-120b`, preserving CMOS/Digital Electronics domain restrictions) and OpenRouter free-tier fallback for cross-model `QUESTION_VALIDATION`.
- **Prompt & Pedagogical Depth Evaluation:** Refine `STUDY_GUIDE_SYSTEM_PROMPT` (`v1.0`) to improve worked numerical/coding examples and omit `formulas`/`examples` on purely descriptive topics.
- **Source-Grounded Learning (V2):** Ground explanations, notes, and exam questions in student-uploaded textbooks, lecture slides, and professor handouts with citation anchoring.
- **Production Hardening:** PostgreSQL migration testing, rate-limit observability, and multi-user deployment security review (not started).
