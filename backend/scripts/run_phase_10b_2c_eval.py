"""Phase 10B.2C Bounded Live Educational Evaluation Runner.

Executes up to 4 sequential live evaluations (or --mock) using the actual application
services (LearningService, NoteService, StudyGuideService) and AIExecutionController:
1. Single-topic Learn: Master's theorem (Unit I) -> LearningService.explain_topic
2. Exam-oriented Notes: 0/1 Knapsack Problem (Unit IV) -> NoteService.generate_note
3. Multi-topic Learn: Prim's & Kruskal's (Unit III) -> StudyGuideService
4. Combined Notes: Binomial Coefficient & Coin changing (Unit IV, 30 min) -> StudyGuideService

Strict limits:
- Provider: gemini only | Model: gemini-3.5-flash-lite only
- Max external requests: 4 | Automatic retries: 0 | Cumulative token cap: 8,000
- Always restores AI_MODE=mock and AI_FREE_ONLY=true in finally.
"""

import argparse
import asyncio
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlmodel import Session, select

from app.core.config import settings
from app.core.database import engine
from app.core.security import hash_password
from app.models.ai_usage import AIOperation, AIProviderCall
from app.models.student import Student
from app.models.subject import Subject, Topic, Unit
from app.schemas.learn import TopicExplanationRequest
from app.schemas.note import NoteGenerateRequest
from app.schemas.study_guide import GenerationScopeInput, StudyGuideCreateRequest
from app.schemas.subject import SyllabusConfirmInput, SyllabusTopicInput, SyllabusUnitInput
from app.schemas.syllabus import SyllabusExtractionResult
from app.services.ai.errors import sanitize_sensitive_data
from app.services.ai.health_tracker import AIHealthTracker
from app.services.ai.quota_manager import AIQuotaManager
from app.services.learning_service import LearningService
from app.services.llm_client import reset_llm_client
from app.services.note_service import NoteService
from app.services.study_guide_service import StudyGuideService
from app.services.subject_service import create_subject_with_syllabus
from app.services.syllabus_service import normalize_extraction_subtopics

MAX_CALLS = 4
MAX_CUMULATIVE_TOKENS = 8000
OUT_DIR = Path(r"d:\Study\docs\phase10b_2c_live_samples")
RETRY_JSON = Path(r"d:\Study\docs\phase10b_2b_retry_samples\retry_eval_result.json")

BUDGET_PLAN = [
    {
        "eval_id": 1,
        "name": "Single-topic Learn: Master's theorem",
        "service": "LearningService.explain_topic",
        "task": "DETAILED_EXPLANATION",
        "scope": "Unit- I : Introduction -> Masters' theorem",
        "est_input_tokens": 550,
        "max_output_tokens": 1350,
        "est_total_reservation": 1900,
        "expected_calls": 1,
    },
    {
        "eval_id": 2,
        "name": "Exam-oriented Notes: 0/1 Knapsack Problem",
        "service": "NoteService.generate_note",
        "task": "NOTES_GENERATION",
        "scope": "Unit IV: Dynamic Programming -> 0/1 Knapsack Problem",
        "est_input_tokens": 550,
        "max_output_tokens": 1450,
        "est_total_reservation": 2000,
        "expected_calls": 1,
    },
    {
        "eval_id": 3,
        "name": "Multi-topic Learn: Prim's & Kruskal's algorithms",
        "service": "StudyGuideService (multi_topic learn)",
        "task": "DETAILED_EXPLANATION",
        "scope": "Unit -III : GREEDY Technique -> Prim's algorithm, Kruskal's algorithm",
        "est_input_tokens": 650,
        "max_output_tokens": 1400,
        "est_total_reservation": 2050,
        "expected_calls": 1,
    },
    {
        "eval_id": 4,
        "name": "Combined Notes: Binomial Coefficient & Coin changing",
        "service": "StudyGuideService (multi_topic notes, 30m)",
        "task": "NOTES_GENERATION",
        "scope": "Unit IV: Dynamic Programming -> Binomial Coefficient, Coin changing problem",
        "est_input_tokens": 650,
        "max_output_tokens": 1400,
        "est_total_reservation": 2050,
        "expected_calls": 1,
    },
]


def setup_isolated_daa_course(session: Session, suffix: str = "live") -> Dict[str, Any]:
    email = f"c2c_qa_{suffix}@example.com"
    student = session.exec(select(Student).where(Student.email == email)).first()
    if not student:
        student = Student(
            email=email,
            full_name=f"Phase 10B2C QA ({suffix})",
            hashed_password=hash_password("Password123!"),
        )
        session.add(student)
        session.commit()
        session.refresh(student)

    existing_subj = session.exec(
        select(Subject).where(Subject.student_id == student.id, Subject.name == "Design and Analysis of Algorithms")
    ).first()
    if not existing_subj:
        if RETRY_JSON.exists():
            raw = json.loads(RETRY_JSON.read_text(encoding="utf-8"))["extraction"]
        else:
            raw = {
                "subject_name": "Design and Analysis of Algorithms",
                "course_code": "DAA-101",
                "units": [
                    {
                        "title": "Unit 1: Introduction",
                        "order": 1,
                        "topics": [
                            {"title": "Masters' theorem", "order": 1, "description": "Asymptotic recurrence analysis"},
                            {"title": "Asymptotic Notations", "order": 2, "description": "Big-O, Omega, Theta"},
                        ],
                    },
                    {
                        "title": "Unit 2: Greedy Technique",
                        "order": 2,
                        "topics": [
                            {"title": "Fractional Knapsack", "order": 1, "description": "Greedy optimization"},
                        ],
                    },
                    {
                        "title": "Unit 3: Dynamic Programming",
                        "order": 3,
                        "topics": [
                            {"title": "0/1 Knapsack Problem", "order": 1, "description": "DP table recurrence"},
                        ],
                    },
                ],
            }
        ext = normalize_extraction_subtopics(SyllabusExtractionResult.model_validate(raw))
        confirm_in = SyllabusConfirmInput(
            name=ext.subject_name or "Design and Analysis of Algorithms",
            course_code=ext.course_code or "MM1001B",
            description="Phase 10B.2C Isolated DAA Acceptance Course",
            units=[
                SyllabusUnitInput(
                    title=u.title,
                    order=u.order,
                    topics=[
                        SyllabusTopicInput(title=t.title, order=t.order, description=t.description)
                        for t in u.topics
                    ],
                )
                for u in ext.units
            ],
        )
        existing_subj = create_subject_with_syllabus(session, student.id, confirm_in)

    units = session.exec(select(Unit).where(Unit.subject_id == existing_subj.id).order_by(Unit.order)).all()
    topics_by_title: Dict[str, Topic] = {}
    for u in units:
        for t in session.exec(select(Topic).where(Topic.unit_id == u.id).order_by(Topic.order)).all():
            topics_by_title[f"{u.order}:{t.title}"] = t

    return {"student": student, "subject": existing_subj, "units": units, "topics": topics_by_title}


def _snapshot_ops(session: Session, student_id: int) -> List[int]:
    return [o.id for o in session.exec(select(AIOperation).where(AIOperation.student_id == student_id)).all()]


def _collect_new_ops(session: Session, student_id: int, before_ids: List[int]) -> List[Dict[str, Any]]:
    ops = session.exec(
        select(AIOperation).where(AIOperation.student_id == student_id, AIOperation.id.notin_(before_ids))
    ).all()
    out = []
    for o in ops:
        calls = session.exec(select(AIProviderCall).where(AIProviderCall.operation_id == o.operation_id)).all()
        out.append(
            {
                "operation_id": o.operation_id,
                "task_category": o.task_category,
                "status": o.status,
                "execution_mode": o.execution_mode,
                "actual_calls_count": o.actual_calls_count,
                "input_tokens": o.total_input_tokens,
                "output_tokens": o.total_output_tokens,
                "total_tokens": o.total_tokens,
                "unknown_tokens_count": o.unknown_tokens_count,
                "latency_ms": o.total_latency_ms,
                "calls": [
                    {
                        "provider": c.provider_id,
                        "requested_model": c.requested_model,
                        "actual_model": c.actual_model,
                        "status": c.status,
                        "latency_ms": c.latency_ms,
                    }
                    for c in calls
                ],
            }
        )
    return out


async def run_evals(steps: List[int], live: bool = False) -> Dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    orig = {
        "AI_MODE": settings.AI_MODE,
        "AI_AUTHORIZATION_TIER": settings.AI_AUTHORIZATION_TIER,
        "AI_FREE_ONLY": settings.AI_FREE_ONLY,
        "AI_MAX_RETRIES": settings.AI_MAX_RETRIES,
        "GEMINI_ENABLED": settings.GEMINI_ENABLED,
        "GEMINI_MODEL": settings.GEMINI_MODEL,
        "GROQ_ENABLED": settings.GROQ_ENABLED,
        "OPENROUTER_ENABLED": settings.OPENROUTER_ENABLED,
    }

    summary: Dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "live": live,
        "max_calls": MAX_CALLS,
        "max_cumulative_tokens": MAX_CUMULATIVE_TOKENS,
        "calls_used": 0,
        "tokens_used": 0,
        "results": {},
    }

    try:
        if live:
            settings.AI_MODE = "restricted_dev_live"
            settings.AI_AUTHORIZATION_TIER = "restricted_dev"
            settings.AI_FREE_ONLY = True
            settings.AI_MAX_RETRIES = 0
            settings.GEMINI_ENABLED = True
            settings.GEMINI_MODEL = "gemini-3.5-flash-lite"
            settings.GROQ_ENABLED = False
            settings.OPENROUTER_ENABLED = False
        else:
            settings.AI_MODE = "mock"
            settings.AI_AUTHORIZATION_TIER = "mock"
            settings.AI_FREE_ONLY = True
            settings.AI_MAX_RETRIES = 0
        reset_llm_client()

        with Session(engine) as session:
            env_data = setup_isolated_daa_course(session, suffix="live" if live else "mock")
            student = env_data["student"]
            subject = env_data["subject"]
            topics = env_data["topics"]
            summary["student_email"] = student.email
            summary["subject_id"] = subject.id

            for step in steps:
                plan_item = next(p for p in BUDGET_PLAN if p["eval_id"] == step)
                if summary["calls_used"] + plan_item["expected_calls"] > MAX_CALLS:
                    summary["results"][f"eval_{step}"] = {"status": "deferred_budget", "reason": "call budget reached"}
                    continue
                if summary["tokens_used"] + plan_item["est_total_reservation"] > MAX_CUMULATIVE_TOKENS:
                    summary["results"][f"eval_{step}"] = {"status": "deferred_budget", "reason": "token budget reached"}
                    continue
                if live and not AIHealthTracker.is_healthy("gemini"):
                    summary["results"][f"eval_{step}"] = {"status": "stopped_unhealthy"}
                    break

                before_ids = _snapshot_ops(session, student.id)
                try:
                    if step == 1:
                        t_mt = topics["1:Masters' theorem"]
                        req = TopicExplanationRequest(
                            mode="detailed",
                            custom_instruction="Provide a detailed explanation of Master's Theorem including T(n)=aT(n/b)+f(n), assumptions, comparison with n^(log_b a), all 3 cases, regularity condition, at least one worked recurrence, and limitations.",
                        )
                        out = await LearningService.explain_topic(session, t_mt.id, student, req)
                        parsed = out.model_dump(mode="json")
                    elif step == 2:
                        t_ks = topics["4:0/1 Knapsack Problem"]
                        req = NoteGenerateRequest(
                            subject_id=subject.id,
                            unit_id=t_ks.unit_id,
                            topic_id=t_ks.id,
                            note_type="exam_oriented",
                            custom_instruction="Explain the algorithm in simple engineering exam language. Include the recurrence, base cases, a small solved numerical example, the DP table, optimal item selection, final answer and the steps a student should write in an examination.",
                        )
                        out = await NoteService.generate_or_get_note(session, student, req)
                        parsed = out.model_dump(mode="json")
                    elif step == 3:
                        t_prim = topics["3:Prim's algorithm"]
                        t_krus = topics["3:Kruskal's algorithm"]
                        req = StudyGuideCreateRequest(
                            subject_id=subject.id,
                            scope=GenerationScopeInput(scope_type="multi_topic", topic_ids=[t_prim.id, t_krus.id]),
                            material_type="learn_guide",
                            study_purpose="learn_from_scratch",
                            format_or_mode="detailed",
                            detail_level="standard",
                            custom_instruction="Explain both algorithms using simple language, compare their working principles and provide a small worked minimum spanning tree example.",
                        )
                        out = await StudyGuideService.create_and_generate(session, student, req)
                        parsed = out.model_dump(mode="json")
                    elif step == 4:
                        t_bin = topics["4:Binomial Coefficient"]
                        t_coin = topics["4:Coin changing problem"]
                        req = StudyGuideCreateRequest(
                            subject_id=subject.id,
                            scope=GenerationScopeInput(scope_type="multi_topic", topic_ids=[t_bin.id, t_coin.id]),
                            material_type="notes_guide",
                            study_purpose="exam_prep",
                            format_or_mode="quick_revision",
                            available_time_minutes=30,
                            detail_level="concise",
                            custom_instruction="Create concise exam-ready notes covering definitions, recurrences, assumptions, small solved examples and common mistakes. For coin changing, clearly specify whether minimum coins or number of combinations is solved.",
                        )
                        out = await StudyGuideService.create_and_generate(session, student, req)
                        parsed = out.model_dump(mode="json")
                    else:
                        raise ValueError(f"Unknown step {step}")

                    new_ops = _collect_new_ops(session, student.id, before_ids)
                    step_calls = sum(o["actual_calls_count"] for o in new_ops)
                    step_tokens = sum(o["total_tokens"] for o in new_ops)
                    summary["calls_used"] += step_calls
                    summary["tokens_used"] += step_tokens

                    step_payload = {
                        "status": "completed",
                        "plan": plan_item,
                        "operations": new_ops,
                        "parsed_output": parsed,
                    }
                    summary["results"][f"eval_{step}"] = {
                        "status": "completed",
                        "calls": step_calls,
                        "tokens": step_tokens,
                        "operations": new_ops,
                    }
                    prefix = "live" if live else "mock"
                    (OUT_DIR / f"{prefix}_eval_{step}.json").write_text(
                        json.dumps(step_payload, indent=2, ensure_ascii=False), encoding="utf-8"
                    )
                except Exception as exc:
                    new_ops = _collect_new_ops(session, student.id, before_ids)
                    summary["calls_used"] += sum(o["actual_calls_count"] for o in new_ops)
                    summary["tokens_used"] += sum(o["total_tokens"] for o in new_ops)
                    summary["results"][f"eval_{step}"] = {
                        "status": "failed",
                        "error_type": type(exc).__name__,
                        "error": sanitize_sensitive_data(str(exc)),
                        "operations": new_ops,
                    }
                    break

        return summary
    finally:
        for k, v in orig.items():
            setattr(settings, k, v)
        reset_llm_client()


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 10B.2C Bounded Evaluation Runner")
    parser.add_argument("--plan", action="store_true", help="Print deterministic budget plan and exit")
    parser.add_argument("--live", action="store_true", help="Execute in restricted_dev_live mode")
    parser.add_argument("--steps", default="1,2,3,4", help="Comma-separated evaluation steps (1-4)")
    args = parser.parse_args()

    if args.plan:
        total_calls = sum(p["expected_calls"] for p in BUDGET_PLAN)
        total_res = sum(p["est_total_reservation"] for p in BUDGET_PLAN)
        print(json.dumps({"plan": BUDGET_PLAN, "total_calls": total_calls, "total_reservation": total_res}, indent=2))
        return

    steps = [int(s.strip()) for s in args.steps.split(",") if s.strip()]
    res = asyncio.run(run_evals(steps=steps, live=args.live))
    prefix = "live" if args.live else "mock"
    (OUT_DIR / f"{prefix}_summary.json").write_text(
        json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Done ({prefix}): calls_used={res['calls_used']}/{MAX_CALLS}, tokens_used={res['tokens_used']}/{MAX_CUMULATIVE_TOKENS}")


if __name__ == "__main__":
    main()
