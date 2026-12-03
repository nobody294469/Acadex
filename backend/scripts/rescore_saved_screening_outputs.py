import json
from pathlib import Path
from evaluations.metrics.deterministic_metrics import DeterministicMetrics
from evaluations.types import BenchmarkCase

dataset_path = Path("backend/evaluations/datasets/academic_corpus_v1.json")
with open(dataset_path, "r", encoding="utf-8") as f:
    corpus = {c["case_id"]: BenchmarkCase.model_validate(c) for c in json.load(f)}

results_dir = Path("backend/evaluations/results")
files = {
    "Gemini 3.5 Flash-Lite": "gemini_gemini-3.5-flash-lite_20261128_125426.json",
    "OpenAI GPT-OSS 120B (Groq)": "groq_openai_gpt-oss-120b_20261128_125451.json",
    "NVIDIA Nemotron 3 Ultra 550B (OpenRouter)": "openrouter_nvidia_nemotron-3-ultra-550b-a55b_free_20261128_125733.json"
}

consolidated_records = {}

print("=" * 85)
print("OFFLINE RESCORING OF SAVED LIVE SCREENING ARTIFACTS")
print("=" * 85)

for model_name, fname in files.items():
    fpath = results_dir / fname
    with open(fpath, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"\n--- {model_name} ({data['model_id']}) ---")
    orig_passed = data["passed_cases_count"]
    orig_score = data["overall_score_percentage"]
    orig_crit = data["critical_failures_count"]

    rescored_results = []
    for cr in data["case_results"]:
        cid = cr["case_id"]
        raw_output = cr["details"].get("raw_output", "")
        case = corpus.get(cid)
        if not case:
            continue

        # Re-score with updated metrics
        new_score = DeterministicMetrics.evaluate_case(case, raw_output)
        rescored_results.append({
            "case_id": cid,
            "task_category": case.task_category.value,
            "original_passed": cr["passed"],
            "original_score": cr["score_percentage"],
            "original_critical_fail": cr["critical_gate_failed"],
            "original_critical_reason": cr.get("critical_gate_reason"),
            "corrected_passed": new_score.passed,
            "corrected_score": new_score.score_percentage,
            "corrected_critical_fail": new_score.critical_gate_failed,
            "corrected_critical_reason": new_score.critical_gate_reason,
            "manual_review_required": new_score.manual_review_required,
            "confidence_assessment": new_score.confidence_assessment,
            "latency_ms": cr["details"].get("latency_ms", 0.0),
            "tokens_consumed": cr["details"].get("tokens_consumed", 0),
            "raw_output": raw_output
        })

        status_change = f"Passed: {cr['passed']} -> {new_score.passed} | Score: {cr['score_percentage']}% -> {new_score.score_percentage}%"
        crit_change = f"CritFail: {cr['critical_gate_failed']} -> {new_score.critical_gate_failed}"
        print(f"  [{cid}] {status_change} | {crit_change}")
        if new_score.critical_gate_failed:
            print(f"      Reason: {new_score.critical_gate_reason}")

    corr_passed = sum(1 for r in rescored_results if r["corrected_passed"])
    corr_score = sum(r["corrected_score"] for r in rescored_results) / len(rescored_results)
    corr_crit = sum(1 for r in rescored_results if r["corrected_critical_fail"])

    print(f"Summary for {model_name}:")
    print(f"  Original:  Passed: {orig_passed}/6 | Score: {orig_score}% | Critical Fails: {orig_crit}")
    print(f"  Corrected: Passed: {corr_passed}/6 | Score: {round(corr_score, 2)}% | Critical Fails: {corr_crit}")

    consolidated_records[model_name] = {
        "model_id": data["model_id"],
        "provider_id": data["provider_id"],
        "original_summary": {
            "passed_cases": orig_passed,
            "overall_score": orig_score,
            "critical_fails": orig_crit
        },
        "corrected_summary": {
            "passed_cases": corr_passed,
            "overall_score": round(corr_score, 2),
            "critical_fails": corr_crit
        },
        "case_evaluations": rescored_results
    }

# Save consolidated sanitized local JSON artifact
out_path = Path("backend/evaluations/results/consolidated_live_screening_rescored.json")
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(consolidated_records, f, indent=2)

print(f"\nSaved consolidated rescored artifact to: {out_path}")
