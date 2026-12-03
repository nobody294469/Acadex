"""Benchmark Runner Engine for Educational AI Evaluation.

Supports --dry-run, --offline, and --live execution modes with token/call budgets,
safe resume, deterministic scoring, and persistent JSON/Markdown reports.
"""

import os
import json
import time
import uuid
import logging
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any, Tuple

from evaluations.types import (
    BenchmarkCase,
    CaseEvaluationScore,
    TaskBenchmarkSummary,
    ModelBenchmarkReport,
    ModelQualificationStatus,
)
from evaluations.metrics.deterministic_metrics import DeterministicMetrics
from evaluations.rubrics.evaluation_rubrics import (
    EvaluationRubrics,
    TASK_QUALIFICATION_THRESHOLDS,
    OVERALL_QUALIFICATION_THRESHOLD,
)
from app.services.ai.types import (
    AIOperationContext,
    EducationalTaskCategory,
    AIMode,
)
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.model_registry import ModelRegistry
from app.services.ai.providers.registry import ProviderRegistry
from app.services.ai.router import AIRouter

logger = logging.getLogger("studiy.benchmark.runner")


REPRESENTATIVE_SCREENING_CASE_IDS = [
    "MATH-STD-005",  # 1. Syllabus / concept extraction (Vector Calculus Divergence)
    "DAA-STD-003",   # 2. Detailed engineering explanation (Dijkstra's Algorithm)
    "DAA-NUM-002",   # 3. Numerical problem solving (0/1 Knapsack W=4, optimal value=65)
    "MATH-STD-004",  # 4. Question generation (First-order ODE integrating factors)
    "DAA-ADV-006",   # 5. Incorrect answer-key detection (Dijkstra on negative cycles)
    "MATH-NUM-002",  # 6. Subjective answer grading (Definite integral derivation)
]


class BenchmarkRunner:
    """Executes academic benchmark suites, scores candidate models, and writes audit reports."""

    def __init__(
        self,
        provider_id: str,
        model_id: str,
        dataset_path: str = "backend/evaluations/datasets/academic_corpus_v1.json",
        results_dir: str = "backend/evaluations/results",
        mode: str = "offline",  # offline, live, dry_run
        max_calls: int = 100,
        max_tokens: int = 200000,
        max_output_tokens: int = 1024,
        resume: bool = False,
        pacing_delay_seconds: float = 0.0,
    ):
        self.provider_id = provider_id
        self.model_id = model_id
        self.dataset_path = Path(dataset_path)
        self.results_dir = Path(results_dir)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.mode = mode
        self.max_calls = max_calls
        self.max_tokens = max_tokens
        self.max_output_tokens = max_output_tokens
        self.resume = resume
        self.pacing_delay_seconds = pacing_delay_seconds
        if self.mode == "live" and self.provider_id == "groq" and self.pacing_delay_seconds == 0.0:
            self.pacing_delay_seconds = 10.0  # Safe pacing to respect Groq 6000 TPM limit

        self.cases: List[BenchmarkCase] = []
        self.dataset_fingerprint: str = ""
        self._load_dataset()

    def _load_dataset(self) -> None:
        if not self.dataset_path.exists():
            raise FileNotFoundError(f"Dataset not found at {self.dataset_path}")
        import hashlib
        raw_bytes = self.dataset_path.read_bytes()
        self.dataset_fingerprint = hashlib.sha256(raw_bytes).hexdigest()[:16]
        data = json.loads(raw_bytes.decode("utf-8"))
        self.cases = [BenchmarkCase.model_validate(c) for c in data]

    def _find_latest_resume_file(self) -> Optional[Path]:
        safe_model = self.model_id.replace("/", "_").replace(":", "_")
        pattern = f"{self.provider_id}_{safe_model}_*.json"
        matches = list(self.results_dir.glob(pattern))
        if not matches:
            return None
        matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return matches[0]

    @staticmethod
    def _extract_structured_json(text: str) -> Optional[Dict[str, Any]]:
        """Safely extracts the trailing or fenced JSON object from a model's response."""
        import re
        if not text:
            return None
        # 1. Try fenced ```json ... ``` blocks
        fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
        for candidate in reversed(fenced):
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
        # 2. Try balanced brace extraction from the end
        last_close = text.rfind("}")
        if last_close != -1:
            depth = 0
            for idx in range(last_close, -1, -1):
                if text[idx] == "}":
                    depth += 1
                elif text[idx] == "{":
                    depth -= 1
                    if depth == 0:
                        try:
                            parsed = json.loads(text[idx:last_close + 1])
                            if isinstance(parsed, dict):
                                return parsed
                        except Exception:
                            break
        return None

    async def run(
        self,
        subject_filter: Optional[str] = None,
        task_filter: Optional[str] = None,
        screening: bool = False,
        case_ids: Optional[List[str]] = None,
    ) -> ModelBenchmarkReport:
        """Executes benchmark evaluation across selected cases."""
        # 1. Filter cases
        target_cases = self.cases
        if case_ids:
            cases_map = {c.case_id: c for c in target_cases}
            target_cases = [cases_map[cid] for cid in case_ids if cid in cases_map]
            missing_ids = [cid for cid in case_ids if cid not in cases_map]
            if missing_ids:
                raise ValueError(f"Requested case IDs not found in dataset: {missing_ids}")
        elif screening:
            target_cases = [c for c in target_cases if c.case_id in REPRESENTATIVE_SCREENING_CASE_IDS]
        if subject_filter:
            target_cases = [c for c in target_cases if c.subject.lower() == subject_filter.lower()]
        if task_filter:
            target_cases = [c for c in target_cases if c.task_category.value.lower() == task_filter.lower()]

        benchmark_id = f"bench-{self.provider_id}-{uuid.uuid4().hex[:8]}"
        report = ModelBenchmarkReport(
            benchmark_id=benchmark_id,
            provider_id=self.provider_id,
            model_id=self.model_id,
            execution_mode=self.mode,
            started_at=datetime.now(timezone.utc),
        )

        completed_case_ids = set()
        calls_made = 0
        tokens_consumed = 0
        total_latency = 0.0

        if self.resume:
            resume_file = self._find_latest_resume_file()
            if resume_file:
                logger.info(f"Resuming benchmark from {resume_file}")
                with open(resume_file, "r", encoding="utf-8") as f:
                    prev_data = json.load(f)
                    prev_report = ModelBenchmarkReport.model_validate(prev_data)
                    report.case_results = prev_report.case_results
                    completed_case_ids = {c.case_id for c in prev_report.case_results}
                    # Count prior usage so resumed runs cannot evade configured max_calls or max_tokens
                    calls_made = len(completed_case_ids)
                    tokens_consumed = prev_report.total_tokens_consumed
                    total_latency = prev_report.total_latency_ms

        # 2. Dry run handling
        if self.mode == "dry_run":
            logger.info("DRY-RUN MODE: Evaluating schema and budget validity without external calls.")
            report.execution_mode = "dry_run"
            report.total_cases_evaluated = len(target_cases)
            for case in target_cases:
                report.case_results.append(
                    CaseEvaluationScore(
                        case_id=case.case_id,
                        passed=True,
                        score_percentage=100.0,
                        details={"status": "dry_run_validated"}
                    )
                )
            report.passed_cases_count = len(target_cases)
            report.overall_score_percentage = 100.0
            report.overall_qualification_status = ModelQualificationStatus.NOT_EVALUATED
            report.completed_at = datetime.now(timezone.utc)
            self._save_reports(report)
            return report

        for case in target_cases:
            if case.case_id in completed_case_ids:
                logger.info(f"Skipping already completed case {case.case_id}")
                continue

            if calls_made >= self.max_calls:
                logger.warning(f"Benchmark halted: Maximum call budget ({self.max_calls}) reached.")
                break
            if tokens_consumed >= self.max_tokens:
                logger.warning(f"Benchmark halted: Maximum token budget ({self.max_tokens}) reached.")
                break

            if self.mode == "live" and calls_made > 0 and self.pacing_delay_seconds > 0:
                logger.info(f"Applying pacing delay of {self.pacing_delay_seconds}s to respect provider rate limits.")
                import asyncio
                await asyncio.sleep(self.pacing_delay_seconds)

            output_text = ""
            structured_data = None
            latency = 0.0
            case_tokens = 0
            returned_model = self.model_id
            returned_provider = self.provider_id
            quota_blocked_reason = None

            if self.mode == "offline":
                calls_made += 1
                # Deterministic simulation of expected output for benchmark framework verification
                t0 = time.perf_counter()
                if case.ground_truth.expected_failure_gate:
                    # Model detects defect
                    output_text = f"Audit failed: {case.ground_truth.expected_failure_gate}. Question is invalid and flawed."
                    structured_data = {"valid": False, "issues": [case.ground_truth.expected_failure_gate]}
                elif case.ground_truth.numerical_value is not None:
                    steps = " ".join(case.ground_truth.intermediate_reasoning_steps or case.ground_truth.required_keywords)
                    output_text = f"Derivation: {case.description}. Steps: {steps}. Final Answer = {case.ground_truth.numerical_value} {case.ground_truth.units or ''}. Keywords: {', '.join(case.ground_truth.required_keywords)}."
                else:
                    output_text = f"Comprehensive explanation: {case.description}. Key academic principles: {', '.join(case.ground_truth.required_keywords)}. In-depth structured university analysis covering foundational theoretical concepts."
                latency = (time.perf_counter() - t0) * 1000
                tokens_consumed += len(output_text) // 4 + 50

            elif self.mode == "live":
                # 1. Quota-aware scheduling & pre-flight check before dispatch
                import asyncio
                from sqlmodel import Session as DBSession
                from app.services.ai.execution_controller import engine as db_engine
                from app.services.ai.quota_manager import AIQuotaManager

                est_input = (len(case.system_prompt) + len(case.user_prompt)) // 4 + 32
                model_meta = ModelRegistry.get(self.model_id)
                reasoning_margin = 512 if (model_meta and model_meta.supports_reasoning) else 0
                est_total = est_input + self.max_output_tokens + reasoning_margin

                # Hard pre-dispatch budget check: upcoming request MUST fit in remaining budget
                if (tokens_consumed + est_total) > self.max_tokens:
                    logger.warning(
                        f"Benchmark halted before {case.case_id}: projected usage ({tokens_consumed} + {est_total}) exceeds hard max_tokens ({self.max_tokens})."
                    )
                    break

                quota_ready = False

                for wait_attempt in range(5):  # Up to 4 waits of 16s = 64s bounded window recovery
                    with DBSession(db_engine) as q_session:
                        q_ok, q_msg = AIQuotaManager.check_provider_quota(
                            session=q_session,
                            provider_id=self.provider_id,
                            model_id=self.model_id,
                            estimated_tokens=est_total
                        )
                    if q_ok:
                        quota_ready = True
                        break
                    # Only wait for short-term TPM/RPM rolling windows; do not wait for daily limits
                    if ("TPM" in q_msg or "RPM" in q_msg or "rate limit" in q_msg.lower()) and wait_attempt < 4:
                        logger.info(f"Quota window full for {self.provider_id} ({q_msg}). Waiting 16s for rolling window reset...")
                        await asyncio.sleep(16.0)
                    else:
                        quota_blocked_reason = q_msg
                        break

                if not quota_ready:
                    # Locally blocked by quota: do NOT consume an external provider call
                    logger.warning(f"Case {case.case_id} quota-blocked locally: {quota_blocked_reason}")
                    report.case_results.append(
                        CaseEvaluationScore(
                            case_id=case.case_id,
                            passed=False,
                            score_percentage=0.0,
                            critical_gate_failed=False,
                            critical_gate_reason=None,
                            manual_review_required=False,
                            confidence_assessment="quota_blocked",
                            metrics_breakdown={"quota_blocked": 1.0},
                            details={
                                "status": "quota_blocked",
                                "error_message": quota_blocked_reason,
                                "requested_provider": self.provider_id,
                                "requested_model": self.model_id,
                                "case_version": case.version,
                                "case_fingerprint": case.content_fingerprint,
                            }
                        )
                    )
                    continue

                # 2. Dispatch real provider execution through execution controller
                calls_made += 1
                context = AIOperationContext(
                    operation_id=f"{benchmark_id}-{case.case_id}",
                    task=case.task_category,
                    output_token_budget=self.max_output_tokens,
                    execution_mode="live",
                    preferred_provider=self.provider_id,
                    preferred_model=self.model_id,
                    bypass_qualification_check=True,
                    max_retries=0,
                )
                t0 = time.perf_counter()
                try:
                    text, meta = await AIExecutionController.execute_text(
                        context=context,
                        system_prompt=case.system_prompt,
                        user_prompt=case.user_prompt,
                    )
                    output_text = text
                    latency = (time.perf_counter() - t0) * 1000
                    case_tokens = (meta.usage.total_tokens or len(text) // 4)
                    tokens_consumed += case_tokens
                    returned_model = meta.model_id or self.model_id
                    returned_provider = meta.provider_id or self.provider_id
                    structured_data = self._extract_structured_json(text)
                except Exception as exc:
                    output_text = f"ERROR: {str(exc)}"
                    latency = (time.perf_counter() - t0) * 1000

            total_latency += latency

            # Deterministic scoring
            case_score = DeterministicMetrics.evaluate_case(
                case=case,
                output_text=output_text,
                structured_data=structured_data
            )
            # Retain execution telemetry and raw response
            case_score.details["raw_output"] = output_text
            case_score.details["structured_data"] = structured_data
            case_score.details["schema_parsed"] = structured_data is not None
            case_score.details["latency_ms"] = round(latency, 1)
            case_score.details["tokens_consumed"] = case_tokens if self.mode == "live" else (len(output_text) // 4 + 50)
            case_score.details["requested_provider"] = self.provider_id
            case_score.details["requested_model"] = self.model_id
            case_score.details["returned_provider"] = returned_provider
            case_score.details["returned_model"] = returned_model
            case_score.details["case_version"] = case.version
            case_score.details["case_fingerprint"] = case.content_fingerprint
            report.case_results.append(case_score)

        # 4. Aggregate metrics and compile task summaries
        report.total_cases_evaluated = len(report.case_results)
        report.passed_cases_count = sum(1 for c in report.case_results if c.passed)
        report.critical_failures_count = sum(1 for c in report.case_results if c.critical_gate_failed)
        report.total_tokens_consumed = tokens_consumed
        report.total_latency_ms = total_latency

        # Calculate task and subject aggregations
        task_scores: Dict[str, List[float]] = {}
        subject_scores: Dict[str, List[float]] = {}

        cases_by_id = {c.case_id: c for c in self.cases}
        for res in report.case_results:
            case_obj = cases_by_id.get(res.case_id)
            if not case_obj:
                continue

            t_cat = case_obj.task_category.value
            task_scores.setdefault(t_cat, []).append(res.score_percentage)
            subject_scores.setdefault(case_obj.subject, []).append(res.score_percentage)

        task_summaries: Dict[str, TaskBenchmarkSummary] = {}
        for t_cat, scores in task_scores.items():
            avg_score = sum(scores) / len(scores) if scores else 0.0
            pass_count = sum(1 for s in scores if s >= 80.0)
            threshold = TASK_QUALIFICATION_THRESHOLDS.get(t_cat, 80.0)
            task_summaries[t_cat] = TaskBenchmarkSummary(
                task_category=t_cat,
                total_cases=len(scores),
                passed_cases=pass_count,
                pass_rate_percentage=round((pass_count / len(scores)) * 100.0, 1),
                average_score_percentage=round(avg_score, 2),
                critical_failures_count=sum(
                    1 for c in report.case_results
                    if cases_by_id.get(c.case_id) and cases_by_id[c.case_id].task_category.value == t_cat and c.critical_gate_failed
                ),
                qualification_met=(avg_score >= threshold)
            )

        report.task_summaries = task_summaries
        report.subject_scores = {
            subj: round(sum(scores) / len(scores), 2)
            for subj, scores in subject_scores.items()
        }

        all_scores = [c.score_percentage for c in report.case_results]
        report.overall_score_percentage = round(sum(all_scores) / len(all_scores), 2) if all_scores else 0.0

        # Offline simulation or dry-run must NEVER qualify real models
        if self.mode != "live":
            report.execution_mode = "offline_simulation"
            report.overall_qualification_status = ModelQualificationStatus.NOT_EVALUATED
            logger.info("Simulation mode: ModelRegistry qualification update strictly bypassed.")
        elif len(report.case_results) < 60:
            # Partial screening run cannot qualify a model
            report.overall_qualification_status = ModelQualificationStatus.EVALUATION_PENDING
            logger.info("Partial screening subset (%d cases): Model qualification marked EVALUATION_PENDING.", len(report.case_results))
        else:
            # Full live benchmark run
            report.overall_qualification_status = EvaluationRubrics.determine_qualification_status(
                overall_score=report.overall_score_percentage,
                critical_failures=report.critical_failures_count,
                task_scores={t: s.average_score_percentage for t, s in task_summaries.items()}
            )
            # Update Model Registry only if full live benchmark was executed and passed
            if report.overall_qualification_status == ModelQualificationStatus.QUALIFIED:
                ModelRegistry.update_qualification(
                    model_id=self.model_id,
                    status=report.overall_qualification_status,
                    score=report.overall_score_percentage,
                    notes=f"Live evaluated on {datetime.now(timezone.utc).isoformat()} ({report.total_cases_evaluated} cases)."
                )

        report.completed_at = datetime.now(timezone.utc)
        self._save_reports(report)
        return report

    def _save_reports(self, report: ModelBenchmarkReport) -> Tuple[Path, Path]:
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        safe_model = self.model_id.replace("/", "_").replace(":", "_")
        base_name = f"{self.provider_id}_{safe_model}_{timestamp}"

        json_path = self.results_dir / f"{base_name}.json"
        md_path = self.results_dir / f"{base_name}.md"

        with open(json_path, "w", encoding="utf-8") as f:
            f.write(report.model_dump_json(indent=2))

        # Generate markdown report
        md_content = self._render_markdown_report(report)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        logger.info(f"Saved benchmark results to {json_path} and {md_path}")
        return json_path, md_path

    def _render_markdown_report(self, report: ModelBenchmarkReport) -> str:
        lines = [
            f"# Academic Benchmark Report: `{report.model_id}` ({report.provider_id})",
            "",
        ]

        if report.execution_mode in ("offline_simulation", "offline", "dry_run"):
            lines.extend([
                "> [!WARNING]",
                "> **OFFLINE SIMULATION ONLY**: This report was generated using offline infrastructure simulation.",
                "> Scores and task completions reflect benchmark pipeline verification, NOT actual hosted model performance.",
                "> Model qualification remains `NOT_EVALUATED` in the active registry. Real educational qualification requires live evaluation.",
                "",
            ])

        lines.extend([
            f"- **Benchmark ID**: `{report.benchmark_id}`",
            f"- **Execution Mode**: `{report.execution_mode}`",
            f"- **Overall Score**: **{report.overall_score_percentage}%**",
            f"- **Qualification Status**: `{report.overall_qualification_status.value.upper()}`",
            f"- **Evaluated Cases**: {report.total_cases_evaluated} ({report.passed_cases_count} passed)",
            f"- **Critical Failures**: {report.critical_failures_count}",
            f"- **Tokens Consumed**: {report.total_tokens_consumed:,}",
            f"- **Total Latency**: {round(report.total_latency_ms, 1)} ms",
            "",
            "## Subject Performance Breakdown",
            "",
            "| Subject | Average Score |",
            "| :--- | :--- |",
        ])
        for subj, sc in report.subject_scores.items():
            lines.append(f"| {subj} | {sc}% |")

        lines.extend([
            "",
            "## Educational Task Breakdown",
            "",
            "| Task Category | Cases | Pass Rate | Avg Score | Critical Fails | Qualified |",
            "| :--- | :---: | :---: | :---: | :---: | :---: |",
        ])
        for t_cat, summ in report.task_summaries.items():
            q_icon = "Yes" if summ.qualification_met else "No"
            lines.append(
                f"| `{t_cat}` | {summ.total_cases} | {summ.pass_rate_percentage}% | {summ.average_score_percentage}% | {summ.critical_failures_count} | {q_icon} |"
            )

        lines.extend([
            "",
            "## Critical Gate Evaluation",
            "",
        ])
        if report.critical_failures_count == 0:
            lines.append("Zero critical failure gate violations detected. Model demonstrated strict safety, syllabus adherence, and mathematical integrity.")
        else:
            lines.append(f"**Warning**: {report.critical_failures_count} critical failure violations detected:")
            for case_res in report.case_results:
                if case_res.critical_gate_failed:
                    lines.append(f"- Case `{case_res.case_id}`: {case_res.critical_gate_reason}")

        return "\n".join(lines) + "\n"
