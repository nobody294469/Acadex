# Acadex — Prioritized Groq Live Qualification Plan (Max 12 Requests)

> **Status:** Preparation only. Zero live inference calls executed during this checkpoint.

## 1. Historical Groq Acceptance Reconciliation
- **3** external Groq (`openai/gpt-oss-120b`) requests were executed during Live Hosted Groq Acceptance:
  - **2** succeeded (`Prim's Algorithm` `200` in `13.63s`; `Dijkstra's Algorithm` `200` in `13.71s`, `1,252` input + `2,107` output = `3,359` total tokens).
  - **1** failed structured-output validation (`503`, malformed `sections` array in `TopicExplanationResponse`; no retry, no mock fallback).
- Only the 3rd request retained full token accounting (`3,359` tokens) because `delete_student_account` previously deleted `AIOperation` and `AIProviderCall` rows for the first two synthetic runs. `delete_student_account` now anonymizes `AIOperation` (`student_id=None`, `subject_id=None`, `final_outcome=None`) so provider/global accounting is preserved across deletions.

## 2. Candidate Models & Capabilities (Groq Free Tier: 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD)

| Model ID | Modalities | Strict `json_schema` | Reasoning | Current Restrictions & Hosted Eligibility |
| :--- | :--- | :--- | :--- | :--- |
| `openai/gpt-oss-120b` | Text only | Yes (`strict: true`) | Yes | Provisionally authorized for `detailed_explanation`, `numerical_question_generation`, `question_validation` in `algorithms`, `mathematics`, `computer_science`. Blocked for CMOS/Digital/Embedded. |
| `openai/gpt-oss-20b` | Text only | Yes (`strict: true`) | Yes | `NOT_EVALUATED`; candidate for lightweight `simple_explanation` / `notes_generation` screening. |
| `qwen/qwen3.8-27b` | Text + Vision | Yes (`strict: true`) | Yes | `NOT_EVALUATED`; primary candidate to expand coverage across Simple, Notes, Visual Revision, Practice, Assistant, Embedded/Digital (with CMOS still restricted until proven). |

## 3. Prioritized 12-Request Screening Plan (Space >=30s apart for 8,000 TPM)
Fixtures live in [groq_qualification_fixtures.json](file:///d:/Study/backend/tests/fixtures/groq_qualification_fixtures.json):

| # | Model | Task | Domain | Token Budget | Pass Criteria |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Q-01` | `qwen/qwen3.8-27b` | `simple_explanation` | `algorithms` | `1,800` | Strict JSON + accurate `O(log n)` binary search explanation |
| `Q-02` | `qwen/qwen3.8-27b` | `notes_generation` | `mathematics` | `2,400` | Exam-oriented notes on Eigenvalues & diagonalization |
| `Q-03` | `qwen/qwen3.8-27b` | `visual_revision_generation` | `algorithms` | `2,200` | Valid `VisualRevision` schema comparing BFS vs DFS |
| `Q-04` | `qwen/qwen3.8-27b` | `question_generation` | `algorithms` | `2,000` | Accurate Merge Sort recurrence questions & answer keys |
| `Q-05` | `qwen/qwen3.8-27b` | `subjective_answer_evaluation` | `computer_science` | `1,500` | Catches omitted Coffman condition ("no preemption") |
| `Q-06` | `qwen/qwen3.8-27b` | `follow_up_learning` | `computer_science` | `1,400` | Correctly separates TLB miss from page fault |
| `Q-07` | `qwen/qwen3.8-27b` | `detailed_explanation` | `embedded_systems` | `2,200` | Accurate NVIC priority & tail-chaining without fabricated offsets |
| `Q-08` | `qwen/qwen3.8-27b` | `detailed_explanation` | `digital_electronics` | `2,000` | Accurate SR vs JK race-around & master-slave resolution |
| `Q-09` | `qwen/qwen3.8-27b` | `follow_up_learning` (Vision) | `computer_science` | `1,800` | Reads synthetic BST/flowchart image accurately |
| `Q-10` | `openai/gpt-oss-20b` | `simple_explanation` | `algorithms` | `1,600` | Strict JSON + accurate hashing/load factor explanation |
| `Q-11` | `openai/gpt-oss-20b` | `notes_generation` | `computer_science` | `2,000` | Strict JSON + accurate ACID transaction notes |
| `Q-12` | `openai/gpt-oss-120b` | `simple_explanation` | `mathematics` | `1,800` | Verifies strict `json_schema` fix + accurate Bayes calculation |

*Note:* This 12-request run is an initial screening exercise, not comprehensive model certification; `cmos_circuits` remains restricted unless separately evaluated and proven accurate.
