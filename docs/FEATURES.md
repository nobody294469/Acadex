# Features & Known Limitations

## 1. Verified Capabilities
- **Syllabus Ingestion:** Text paste, PDF, and DOCX extraction into editable `Unit -> Topic` hierarchies.
- **Learn & Notes (Unit-First & Single-Topic):** Multi-scope study guides (`MultiScopeStudio`) with progressive section saving, pause/resume, inline editing, follow-up Q&A, and single-topic workspaces (`TopicLearnWorkspace`, `TopicNotesWorkspace`).
- **Mathematical & Academic Rendering:** Local KaTeX rendering (`MathText`, `RichAcademicContent`) supporting `$...$`, `$$...$$`, `\(...\)`, `\[...\]`, and bare LaTeX in structured `formulas` fields while preserving backticked code and currency.
- **Visual Revision:** Single-unit/topic visual sheets with deterministic format selection and print/PDF export.
- **Practice Examinations & Evaluation:** Configurable unit or whole-syllabus exams (`mcq`, `short_answer`, `long_answer`, `numerical`), independent semantic validation, autosave timer, deterministic MCQ/numerical grading, rubric-based subjective grading, and mistake analysis.
- **Exam Resources (PYQs):** Deterministic-first + bounded AI extraction, topic mapping, frequency analytics, and suggested answers.
- **Personalization:** Light/Dark/System themes, color presets, and live Academic Text Size (`16px`–`22px`).

## 2. Known Limitations
- **Local vs. Provider Quotas:** Local ceilings (`12/hr`, `35/day`, `80,000 tokens/day`, `1` concurrent) are application-side safety caps and do not reflect remaining external provider RPM/RPD/TPM quotas.
- **Same-Model Validation in Single-Provider Mode:** With Groq and OpenRouter disabled, `QUESTION_VALIDATION` uses independent-prompt validation on `gemini-3.5-flash-lite` rather than a second model.
- **Whole-Course Bulk Restrictions:** Multi-unit bulk Learn/Notes guides and multi-unit visual revision packs are blocked in `restricted_dev_live`.
- **Prompt Depth:** `STUDY_GUIDE_SYSTEM_PROMPT` (`v1.0`) may produce condensed worked examples or pseudo-formulas on descriptive topics; prompt tuning is planned for the evaluation phase.
- **Not Production-Certified:** Currently intended for controlled local/personal use only.
