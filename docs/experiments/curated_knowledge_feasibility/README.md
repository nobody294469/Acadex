# Curated Academic Knowledge Feasibility Experiment (2026-12-05)

## Preserved Artifacts
- `curated_knowledge_cards.json`: 10 source-referenced, author-audited engineering knowledge cards (`schema_version: 1.1.0`).
- `evaluation_plan.md`: Pre-registered 12-request matched-pair evaluation plan and factual rubrics.
- `results.json`: Sanitized raw execution outputs, latencies, and token usage for all 12 cases (`E-01`–`E-12`).

## Usage & Provider-Call Reconciliation (12 External Groq Calls, ₹0)
All 12 requests ran against Groq Free (`AI_MAX_RETRIES=0`, zero retries, zero fallbacks) and are recorded in Supabase PostgreSQL (`AIOperation` + `AIProviderCall`, `student_id=None`):

| Outcome Category | Cases | Count | Input / Output / Total Tokens |
| :--- | :--- | :---: | :--- |
| **Succeeded** | `E-07`, `E-08`, `E-10`, `E-11`, `E-12` | 5 | `E-07`: 793/616/1409; `E-08`: 1403/603/2006; `E-10`: 926/533/1459; `E-11`: 851/444/1295; `E-12`: 1047/69/1116 |
| **Completion-Budget Truncation (`400`)** | `E-01`, `E-02`, `E-05`, `E-06` | 4 | Not reported by Groq on HTTP 400 (`max_completion_tokens=1800` reached) |
| **Schema Validation Failure** | `E-03` (`400` missing `approach_used`), `E-04` (local Pydantic missing `title`) | 2 | `E-03`: not reported (`400`); `E-04`: 1594/1099/2693 |
| **Input-Limit Rejection (`413`)** | `E-09` (`VisualRevisionContent` 7,317 > 7,000 ITPM) | 1 | Not reported (`413`) |
| **Total** | `E-01`–`E-12` | **12** | **5 succeeded, 7 failed (₹0)** |

## Minimal Follow-Up Live Verification Plan (Pending Separate Authorization)
Target only the 4 demonstrated failure modes using compact schemas (`CompactExplanationAI`, `CompactNoteAI`, `CompactVisualRevisionAI`) and bounded completion budgets (`<= 4` external Groq calls, `AI_MAX_RETRIES=0`, rolling 8,000 TPM admission):
1. `V-01`: `openai/gpt-oss-120b` + `CompactExplanationAI` (`max_tokens=2800`, grounded `cmos_inverter`).
2. `V-02`: `openai/gpt-oss-20b` + `CompactExplanationAI` (`max_tokens=2200`, grounded `arm7_interrupt_handling`).
3. `V-03`: `qwen/qwen3.8-27b` + `CompactNoteAI` (`max_tokens=2800`, grounded `lpc2148_adc_operation`).
4. `V-04`: `qwen/qwen3.8-27b` + `CompactVisualRevisionAI` (`max_tokens=2600`, grounded `cmos_nand_2`, verifying `< 7,000` ITPM).
