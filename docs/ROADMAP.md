# Roadmap (Verified vs. Planned)

## 1. Completed & Verified Locally (`V1`)
- Syllabus ingestion, editing, and confirmation (`Course -> Unit -> Topic`).
- Unit-first and single-topic Learn & Notes workspaces with local KaTeX rendering and Academic Text Size (`16px`–`22px`).
- Single-unit/topic Visual Revision with print/PDF export.
- Practice Examination generation, batched semantic validation, autosave timer, grading, and mistake analysis.
- Exam Resources (PYQs) extraction, mapping, analytics, and suggested answers.
- Strict free-only AI routing, dispatch-based quota accounting, and startup concurrency recovery.

## 2. Planned / Future Work
- **Multi-Provider Capacity & Quota Expansion (Phase 12 Complete):** Activated `restricted_multi_provider_live` (`gemini-3.5-flash-lite` primary; `groq:openai/gpt-oss-120b` scoped to `algorithms`/`mathematics`/`computer_science` and explicitly restricted from `cmos_circuits`/`digital_electronics`/`embedded_systems`; `openrouter:nvidia/nemotron-3-ultra-550b-a55b:free` async-only; `CLOUDFLARE_ENABLED=false`). Completed Phase 12C acceptance hardening: course deletion cascade, syllabus normalization, Question Bank extraction/mapping/confirmation UX, visual revision SVG/code/contrast rendering, practice lifecycle budget isolation & partial-resume efficiency, and deterministic rubric-sum/evaluation integrity.
- **Deferred Academic Quality Limitations (for Phase 13):**
  - Some generated Notes worked examples (observed in DAA Greedy Huffman Coding and Job Sequencing) can still stop before reaching a complete numerical solution; full solution completion, intermediate tables/trees, and conceptual-vs-numerical separation will be addressed in Phase 13 source-grounded academic generation.
  - Historical `study.db` evaluation/revision artifacts generated prior to Phase 12 closure fixes are preserved untouched as historical records.
- **Source-Grounded Learning — Phase 13A, 13B & 13C Complete:** Implemented course-scoped `Study Materials` workspace (`PDF`, `PPTX`, `DOCX` ingestion with page/slide/section locators, repeated-logo filtering, on-demand PDF page visual extraction, SQLite FTS5 BM25 retrieval with informativeness/stub/Knapsack ranking), integrated three grounding modes (`syllabus_only`, `selected_sources`, `syllabus_plus_selected_sources`), validated citation snapshots, untrusted-source prompt boundaries, and frontend `SourceGroundingSelector` / `SourceCitationsBar` across Learn, Notes, Visual Revision, and Practice (**402 passing backend tests** as of Phase 13C). Phase 13C added the persistent course/unit/topic/page-aware **Academic Assistant** (`AssistantConversation`, `AssistantMessage`, `0015_assistant_conversations`), bounded conversation history + compact summary, single-call execution preserving user messages on provider failures, selective multimodal PDF page image attachment (`gemini-3.5-flash-lite` `image_parts`, with honest text fallback when Pillow/vision is unavailable), and the `Assistant` workspace tab.
- **Production Hardening:** PostgreSQL migration testing, rate-limit observability, and multi-user deployment security review (not started).
