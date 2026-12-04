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
- **Source-Grounded Learning — Phase 13A Complete:** Implemented course-scoped `Study Materials` workspace (`PDF`, `PPTX`, `DOCX` local ingestion with page/slide/section locators, non-text/scanned-page detection, SHA-256 deduplication, SQLite FTS5 BM25 retrieval, preview/download/edit/re-index/delete, and `build_generation_context` contract). Next: **Phase 13B** source-grounded Learn/Notes/Revision/Practice generation integration.
- **Production Hardening:** PostgreSQL migration testing, rate-limit observability, and multi-user deployment security review (not started).
