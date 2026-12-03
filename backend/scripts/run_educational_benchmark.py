"""Command-Line Interface for Educational AI Benchmarking Suite.

Usage:
    python backend/scripts/run_educational_benchmark.py --dry-run
    python backend/scripts/run_educational_benchmark.py --offline --provider gemini --model gemini-2.5-flash
    python backend/scripts/run_educational_benchmark.py --live --provider groq --model llama-3.3-70b-versatile --max-calls 20
"""

import sys
import argparse
import asyncio
import logging
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from evaluations.runners.benchmark_runner import BenchmarkRunner


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run standardized educational AI evaluation benchmark across models and subjects."
    )
    group = parser.add_mutually_exclusive_group(required=False)
    group.add_argument("--dry-run", action="store_true", help="Validate corpus and token budgets without executing calls")
    group.add_argument("--offline", action="store_true", help="Run deterministic offline evaluation simulation")
    group.add_argument("--live", action="store_true", help="Execute live API requests against configured providers")

    parser.add_argument("--provider", type=str, default="gemini", help="Target provider ID (gemini, groq, openrouter)")
    parser.add_argument("--model", type=str, default="gemini-2.5-flash", help="Target model ID")
    parser.add_argument("--subject", type=str, default=None, help="Filter benchmark by subject name")
    parser.add_argument("--task", type=str, default=None, help="Filter benchmark by educational task category")
    parser.add_argument("--dataset", type=str, default="backend/evaluations/datasets/academic_corpus_v1.json", help="Path to evaluation dataset JSON")
    parser.add_argument("--results-dir", type=str, default="backend/evaluations/results", help="Directory to save evaluation reports")
    parser.add_argument("--max-calls", type=int, default=100, help="Maximum API calls allowed for benchmark run")
    parser.add_argument("--max-tokens", type=int, default=200000, help="Maximum total token consumption budget")
    parser.add_argument("--max-output-tokens", type=int, default=1024, help="Maximum output tokens per test case")
    parser.add_argument("--screening", action="store_true", help="Run 6-case representative initial screening suite")
    parser.add_argument("--cases", type=str, default=None, help="Comma-separated list of exact case IDs to execute")
    parser.add_argument("--resume", action="store_true", help="Resume evaluation from previous partial result file")
    parser.add_argument("--pacing-delay", type=float, default=0.0, help="Inter-request pacing delay in seconds to respect rate limits")

    return parser.parse_args()


async def main():
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    mode = "dry_run" if args.dry_run else ("live" if args.live else "offline")

    max_calls = 6 if args.screening and args.max_calls == 100 else args.max_calls
    max_tokens = 12000 if args.screening and args.max_tokens == 200000 else args.max_tokens
    case_ids = [c.strip() for c in args.cases.split(",") if c.strip()] if args.cases else None

    runner = BenchmarkRunner(
        provider_id=args.provider,
        model_id=args.model,
        dataset_path=args.dataset,
        results_dir=args.results_dir,
        mode=mode,
        max_calls=max_calls,
        max_tokens=max_tokens,
        max_output_tokens=args.max_output_tokens,
        resume=args.resume,
        pacing_delay_seconds=args.pacing_delay,
    )

    print("=" * 70)
    print(" EDUCATIONAL AI BENCHMARKING ENGINE")
    print(f" Mode:                {mode.upper()}")
    print(f" Provider:            {args.provider}")
    print(f" Model:               {args.model}")
    print(f" Dataset:             {args.dataset}")
    print(f" Dataset Fingerprint: {runner.dataset_fingerprint}")
    if case_ids:
        print(f" Selected Case IDs:   {', '.join(case_ids)} ({len(case_ids)} cases)")
    elif args.screening:
        print(" Suite:               6-Case Representative Screening")
    else:
        print(f" Suite:               Full Corpus ({len(runner.cases)} cases)")
    print(f" Call Budget:         {max_calls} calls")
    print(f" Token Budget:        {max_tokens:,} tokens")
    print("=" * 70)

    report = await runner.run(
        subject_filter=args.subject,
        task_filter=args.task,
        screening=args.screening,
        case_ids=case_ids,
    )

    print("\n" + "=" * 70)
    print(" BENCHMARK EXECUTION SUMMARY")
    print("=" * 70)
    print(f" Evaluated Cases:     {report.total_cases_evaluated}")
    print(f" Passed Cases:        {report.passed_cases_count} / {report.total_cases_evaluated}")
    print(f" Overall Score:       {report.overall_score_percentage}%")
    print(f" Qualification Tier:  {report.overall_qualification_status.value.upper()}")
    print(f" Critical Gate Fails: {report.critical_failures_count}")
    print(f" Tokens Consumed:     {report.total_tokens_consumed:,}")
    print(f" Latency:             {round(report.total_latency_ms, 1)} ms")
    print("=" * 70)

    return 0 if report.critical_failures_count == 0 else 1


if __name__ == "__main__":
    code = asyncio.run(main())
    sys.exit(code)
