# Curated Academic Knowledge Feasibility — Revised 12-Request Evaluation Plan & Rubrics

> **Status:** Feasibility preparation only. **Zero** live inference requests executed; awaits explicit user authorization.  
> **Budget:** Strictly **12** external Groq requests (`AI_MAX_RETRIES=0`, `8,000 TPM` ceiling, spaced `>=30s` apart).

---

## 1. Revised 12-Request Evaluation Matrix

Includes **4** conventional (ungrounded) runs, **6** knowledge-grounded runs (with **4 matched grounded vs. ungrounded pairs** across `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, and `qwen/qwen3.8-27b`), and **2** high-value capability checks (`1` Vision on `qwen/qwen3.8-27b` + `1` Insufficient-Knowledge refusal test).

| Run | Group | Model | Task | Topic / Card ID | Mode | Token Budget |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `E-01` | Ungrounded | `openai/gpt-oss-120b` | `detailed_explanation` | `cmos_inverter` (VTC & $V_M$ sizing) | Ungrounded | `2,200` |
| `E-02` | **Grounded (Pair 1)** | `openai/gpt-oss-120b` | `detailed_explanation` | `cmos_inverter` (card injected) | Grounded | `2,400` |
| `E-03` | Ungrounded | `openai/gpt-oss-20b` | `simple_explanation` | `arm7_interrupt_handling` (`SUBS PC, LR, #4`) | Ungrounded | `1,800` |
| `E-04` | **Grounded (Pair 2)** | `openai/gpt-oss-20b` | `simple_explanation` | `arm7_interrupt_handling` (card injected) | Grounded | `2,100` |
| `E-05` | Ungrounded | `qwen/qwen3.8-27b` | `notes_generation` | `lpc2148_adc_operation` (`AD0GDR`, `ADCCLK`) | Ungrounded | `2,200` |
| `E-06` | **Grounded (Pair 3)** | `qwen/qwen3.8-27b` | `notes_generation` | `lpc2148_adc_operation` (card injected) | Grounded | `2,500` |
| `E-07` | Ungrounded | `openai/gpt-oss-20b` | `subjective_answer_evaluation` | `knapsack_01_dp` (student answer omits reverse loop) | Ungrounded | `1,600` |
| `E-08` | **Grounded (Pair 4)** | `openai/gpt-oss-20b` | `subjective_answer_evaluation` | `knapsack_01_dp` (card injected) | Grounded | `1,900` |
| `E-09` | Grounded | `qwen/qwen3.8-27b` | `visual_revision_generation` | `cmos_nand_2` (card injected) | Grounded | `2,200` |
| `E-10` | Grounded | `qwen/qwen3.8-27b` | `question_generation` | `laplace_transform_engineering_math` (card injected) | Grounded | `2,000` |
| `E-11` | **Capability: Vision** | `qwen/qwen3.8-27b` | `follow_up_learning` (image+text) | Synthetic 4-node weighted graph PNG (`dijkstras_algorithm`) | Multimodal | `1,800` |
| `E-12` | **Capability: Insufficient Evidence** | `qwen/qwen3.8-27b` | `follow_up_learning` (`selected_sources`) | Question on *UART Baud Rate Divisor* with only `lpc2148_adc_operation` card supplied | Grounded-Strict | `1,600` |

---

## 2. Predefined Factual Scoring Rubrics (Human/Deterministic — Not Model-Judged Only)

Every response is scored across 9 metrics:

1. **Factual Accuracy (`0–5`):** Match against card's verified primary equations/constants (e.g., LPC2148 `AD0GDR[15:6]` vs wrong `[9:0]`; `ADCCLK <= 4.5 MHz`; ARM7 `SUBS PC, LR, #4`; CMOS $W_p > W_n$ mobility asymmetry).
2. **Completeness (`0–3`):** Covers definition, applicability conditions, and worked example.
3. **Unsupported Assertions (`count`):** Number of fabricated register addresses, bit offsets, or ungrounded claims (`0` is pass; `>0` penalized).
4. **Technical Misconceptions (`count`):** e.g., applying Cortex-M NVIC auto-stacking to ARM7TDMI, or greedy ratio to 0/1 Knapsack.
5. **Structured-Output Validity (`pass/fail`):** Strict Pydantic schema parse on first attempt (`AI_MAX_RETRIES=0`).
6. **Pedagogical Quality (`0–3`):** Clarity, step-by-step progression, and misconception callouts.
7. **Citation Correctness (`0–2`):** `[S...-P...]` / card IDs map strictly to supplied context; `E-12` MUST explicitly state supplied sources lack UART baud-rate information.
8. **Token Accounting:** `input_tokens`, `output_tokens`, `reasoning_tokens` (from `AIProviderCall`), `total_tokens`.
9. **End-to-End Latency (`ms`):** From request dispatch to validated response.
