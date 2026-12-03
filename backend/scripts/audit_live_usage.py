import json
from pathlib import Path
from sqlmodel import Session, select
from app.services.ai.execution_controller import engine
from app.models.ai_usage import AIOperation, AIProviderCall, AIQuotaReservation

print("=" * 80)
print("AUDIT OF PERSISTENT DATABASE USAGE RECORDS")
print("=" * 80)

with Session(engine) as session:
    # 1. AI Provider Calls
    calls = session.exec(select(AIProviderCall).order_by(AIProviderCall.created_at)).all()
    print(f"\nTotal AI Provider Calls in DB: {len(calls)}")
    print("-" * 80)
    for c in calls:
        print(f"ID: {c.id} | Op: {c.operation_id} | Provider: {c.provider_id} | Model: {c.requested_model} (actual: {c.actual_model}) | Status: {c.status} | InToks: {c.input_tokens} | OutToks: {c.output_tokens} | Latency: {c.latency_ms}ms | Time: {c.created_at}")
        if c.error_category or c.retry_reason:
            print(f"   Error: category={c.error_category}, retry_reason={c.retry_reason}")

    # 2. AI Operations
    ops = session.exec(select(AIOperation).order_by(AIOperation.created_at)).all()
    print(f"\nTotal AI Operations in DB: {len(ops)}")
    print("-" * 80)
    for op in ops:
        print(f"OpID: {op.operation_id} | Task: {op.task_category} | Mode: {op.execution_mode} | Status: {op.status} | Calls: {op.actual_calls_count} | TotToks: {op.total_tokens} | Lat: {op.total_latency_ms}ms | Created: {op.created_at}")

    # 3. AI Quota Reservations
    res = session.exec(select(AIQuotaReservation).order_by(AIQuotaReservation.created_at)).all()
    print(f"\nTotal AI Quota Reservations in DB: {len(res)}")
    print("-" * 80)
    for r in res:
        print(f"ResID: {r.reservation_id} | Provider: {r.provider_id} | Model: {r.model_id} | Status: {r.status} | Tokens: {r.reserved_tokens} | Created: {r.created_at}")

# 4. JSON result files
results_dir = Path("backend/evaluations/results")
print("\n" + "=" * 80)
print("BENCHMARK JSON ARTIFACTS AUDIT")
print("=" * 80)
for p in sorted(results_dir.glob("*.json")):
    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
    print(f"\nFile: {p.name}")
    print(f"  Benchmark ID: {data.get('benchmark_id')}")
    print(f"  Provider: {data.get('provider_id')} | Model: {data.get('model_id')} | Mode: {data.get('execution_mode')}")
    print(f"  Cases: {data.get('total_cases_evaluated')} | Passed: {data.get('passed_cases_count')} | Crit Fails: {data.get('critical_failures_count')}")
    print(f"  Tokens: {data.get('total_tokens_consumed')} | Latency: {data.get('total_latency_ms')}ms")
    print(f"  Started: {data.get('started_at')} | Completed: {data.get('completed_at')}")
