import json
from pathlib import Path
from sqlmodel import Session, select
from app.services.ai.execution_controller import engine
from app.models.ai_usage import AIProviderCall

results_dir = Path("backend/evaluations/results")
dataset_path = Path("backend/evaluations/datasets/qualification_suite_v1.json")

with open(dataset_path, "r", encoding="utf-8") as f:
    dataset_list = json.load(f)
corpus = {c["case_id"]: c for c in dataset_list}

files = {
    "gemini": "gemini_gemini-3.5-flash-lite_20261128_141636.json",
    "groq": "groq_openai_gpt-oss-120b_20261128_141817.json",
    "openrouter": "openrouter_nvidia_nemotron-3-ultra-550b-a55b_free_20261128_142223.json",
}

consolidated = {
    "evaluation_phase": "Phase 7.2C Final Targeted Live Educational Evaluation",
    "dataset_path": str(dataset_path),
    "models": {}
}

print("=" * 90)
print("FINAL TARGETED LIVE QUALIFICATION ANALYSIS (24 CALLS)")
print("=" * 90)

for pid, fname in files.items():
    fpath = results_dir / fname
    with open(fpath, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"\n>>> PROVIDER: {pid.upper()} | MODEL: {data['model_id']} | BENCHMARK ID: {data['benchmark_id']}")
    print(f"    Evaluated: {data['total_cases_evaluated']} | Passed: {data['passed_cases_count']} | Score: {data['overall_score_percentage']}% | Crit Fails: {data['critical_failures_count']}")
    print(f"    Tokens: {data['total_tokens_consumed']} | Latency: {round(data['total_latency_ms'], 1)} ms")

    case_entries = []
    for cr in data["case_results"]:
        cid = cr["case_id"]
        c_def = corpus.get(cid, {})
        d = cr.get("details", {})
        raw = d.get("raw_output", "")
        s_data = d.get("structured_data")
        print(f"\n  [{cid}] (v{d.get('case_version')}) Passed={cr['passed']} | Score={cr['score_percentage']}% | CritFail={cr['critical_gate_failed']} | SchemaParsed={d.get('schema_parsed')} | Toks={d.get('tokens_consumed')} | Lat={d.get('latency_ms')}ms")
        if cr["critical_gate_failed"]:
            print(f"     CRITICAL REASON: {cr['critical_gate_reason']}")
        if s_data:
            print(f"     STRUCTURED JSON: {json.dumps(s_data)}")
        print(f"     RAW EXCERPT: {raw[:220].replace(chr(10), ' ')}...")

        case_entries.append({
            "case_id": cid,
            "case_version": d.get("case_version"),
            "case_fingerprint": d.get("case_fingerprint"),
            "subject": c_def.get("subject"),
            "topic": c_def.get("topic"),
            "task_category": c_def.get("task_category"),
            "input_system_prompt": c_def.get("system_prompt"),
            "input_user_prompt": c_def.get("user_prompt"),
            "ground_truth": c_def.get("ground_truth"),
            "requested_provider": d.get("requested_provider"),
            "requested_model": d.get("requested_model"),
            "returned_provider": d.get("returned_provider"),
            "returned_model": d.get("returned_model"),
            "passed": cr["passed"],
            "score_percentage": cr["score_percentage"],
            "critical_gate_failed": cr["critical_gate_failed"],
            "critical_gate_reason": cr.get("critical_gate_reason"),
            "manual_review_required": cr.get("manual_review_required"),
            "confidence_assessment": cr.get("confidence_assessment"),
            "metrics_breakdown": cr.get("metrics_breakdown"),
            "schema_parsed": d.get("schema_parsed"),
            "structured_data": s_data,
            "tokens_consumed": d.get("tokens_consumed"),
            "latency_ms": d.get("latency_ms"),
            "raw_output": raw,
        })

    consolidated["models"][pid] = {
        "benchmark_id": data["benchmark_id"],
        "provider_id": data["provider_id"],
        "model_id": data["model_id"],
        "started_at": data["started_at"],
        "completed_at": data["completed_at"],
        "total_cases_evaluated": data["total_cases_evaluated"],
        "passed_cases_count": data["passed_cases_count"],
        "overall_score_percentage": data["overall_score_percentage"],
        "critical_failures_count": data["critical_failures_count"],
        "overall_qualification_status": data["overall_qualification_status"],
        "total_tokens_consumed": data["total_tokens_consumed"],
        "total_latency_ms": data["total_latency_ms"],
        "cases": case_entries
    }

# Query DB records for the 3 benchmark_ids
bench_ids = [consolidated["models"][p]["benchmark_id"] for p in files]
db_calls = []
with Session(engine) as session:
    all_calls = session.exec(select(AIProviderCall).order_by(AIProviderCall.created_at)).all()
    for c in all_calls:
        if any(c.operation_id.startswith(bid) for bid in bench_ids):
            db_calls.append({
                "operation_id": c.operation_id,
                "provider_id": c.provider_id,
                "requested_model": c.requested_model,
                "actual_model": c.actual_model,
                "status": c.status,
                "input_tokens": c.input_tokens,
                "output_tokens": c.output_tokens,
                "total_tokens": c.total_tokens,
                "latency_ms": round(c.latency_ms, 1),
            })

consolidated["persistent_db_calls"] = db_calls
print(f"\nDB Records matched: {len(db_calls)} calls")
print(f"Total DB input tokens: {sum(c['input_tokens'] or 0 for c in db_calls)}")
print(f"Total DB output tokens: {sum(c['output_tokens'] or 0 for c in db_calls)}")
print(f"Total DB total tokens: {sum(c['total_tokens'] or 0 for c in db_calls)}")

out_path = results_dir / "final_qualification_consolidated.json"
with open(out_path, "w", encoding="utf-8") as f:
    json.dump(consolidated, f, indent=2)

print(f"\nSaved consolidated artifact to {out_path}")
