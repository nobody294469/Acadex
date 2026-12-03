import json
from pathlib import Path

results_dir = Path("backend/evaluations/results")

files = {
    "Gemini 3.5 Flash-Lite": "gemini_gemini-3.5-flash-lite_20261128_125426.json",
    "OpenAI GPT-OSS 120B (Groq)": "groq_openai_gpt-oss-120b_20261128_125451.json",
    "NVIDIA Nemotron 3 Ultra 550B (OpenRouter)": "openrouter_nvidia_nemotron-3-ultra-550b-a55b_free_20261128_125733.json"
}

for name, fname in files.items():
    fpath = results_dir / fname
    print("=" * 80)
    print(f"MODEL: {name} ({fname})")
    print("=" * 80)
    with open(fpath, "r", encoding="utf-8") as f:
        data = json.load(f)
    print(f"Overall Score: {data.get('overall_score_percentage')}% | Passed: {data.get('passed_cases_count')}/6 | Critical Fails: {data.get('critical_failures_count')}")
    print(f"Tokens: {data.get('total_tokens_consumed')} | Latency: {round(data.get('total_latency_ms', 0), 1)} ms")
    print("\nCase Details:")
    for cr in data.get("case_results", []):
        cid = cr.get("case_id")
        passed = cr.get("passed")
        score = cr.get("score_percentage")
        crit = cr.get("critical_gate_failed")
        crit_reason = cr.get("critical_gate_reason")
        details = cr.get("details", {})
        raw_output = details.get("raw_output", "")
        toks = details.get("tokens_consumed")
        lat = details.get("latency_ms")
        print(f"\n  [{cid}] Passed: {passed} | Score: {score}% | Critical Fail: {crit} ({crit_reason or 'None'}) | Toks: {toks} | Lat: {lat}ms")
        print(f"  Snippet: {raw_output[:250]}...")
