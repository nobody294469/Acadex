from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session
from app.core.config import settings
from app.core.database import get_session, init_db
from app.models.student import Student
from app.services.auth_service import get_current_student
from app.routers import auth, subjects, learn, notes, tests, mistakes, revision, ai, dashboard, visual_revision, pyq, study_guides, study_materials, assistant, admin, curated_knowledge
from app.services.ai.errors import AIError, AIRateLimitError



@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize SQLite database and tables
    init_db()
    # Recover any interrupted in-progress AI operations left over from a prior server process
    try:
        from app.core.database import engine
        from app.services.ai.quota_manager import AIQuotaManager
        with Session(engine) as session:
            AIQuotaManager.cleanup_expired_reservations(session)
            AIQuotaManager.cleanup_stale_in_progress_operations(session, include_all_on_startup=True)
    except Exception:
        pass
    yield


_is_hosted_prod = (
    (getattr(settings, "DEPLOYMENT_MODE", "personal_local") or "").strip().lower() == "hosted_beta"
    and (getattr(settings, "ENVIRONMENT", "development") or "").strip().lower() == "production"
)

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Acadex — Your personal academic workspace. Backend API for syllabus-based learning, source-grounded studying, examination preparation, visual revision, and personalized academic intelligence.",
    version="1.0.0",
    docs_url=None if _is_hosted_prod else "/docs",
    redoc_url=None if _is_hosted_prod else "/redoc",
    openapi_url=None if _is_hosted_prod else "/openapi.json",
    lifespan=lifespan
)

import time
import logging

logger = logging.getLogger("studiy.api")

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Process-Time", "X-LLM-Latency"],
)


@app.middleware("http")
async def add_process_time_header(request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    process_time = time.perf_counter() - start_time
    response.headers["X-Process-Time"] = f"{process_time:.4f}s"
    if request.url.path.startswith("/api/v1/topics") and request.method == "POST":
        logger.info(f"[TIMING] {request.method} {request.url.path} finished in {process_time:.3f}s")
    return response

# Register domain routers
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(subjects.router, prefix=settings.API_V1_STR)
app.include_router(learn.router, prefix=settings.API_V1_STR)
app.include_router(notes.router, prefix=settings.API_V1_STR)
app.include_router(tests.router, prefix=settings.API_V1_STR)
app.include_router(mistakes.router, prefix=settings.API_V1_STR)
app.include_router(revision.router, prefix=settings.API_V1_STR)
app.include_router(ai.router, prefix=settings.API_V1_STR)
app.include_router(dashboard.router, prefix=settings.API_V1_STR)
app.include_router(visual_revision.router, prefix=settings.API_V1_STR)
app.include_router(pyq.router, prefix=settings.API_V1_STR)
app.include_router(study_guides.router, prefix=settings.API_V1_STR)
app.include_router(study_materials.router, prefix=settings.API_V1_STR)
app.include_router(assistant.router, prefix=settings.API_V1_STR)
app.include_router(admin.router, prefix=settings.API_V1_STR)
app.include_router(curated_knowledge.router, prefix=settings.API_V1_STR)


@app.exception_handler(AIRateLimitError)
async def ai_rate_limit_handler(request: Request, exc: AIRateLimitError):
    return JSONResponse(
        status_code=429,
        content={"detail": str(exc), "error_type": "rate_limit"},
    )


@app.exception_handler(AIError)
async def ai_error_handler(request: Request, exc: AIError):
    return JSONResponse(
        status_code=503,
        content={"detail": str(exc), "error_type": "ai_unavailable"},
    )


def _resolve_git_commit() -> str:
    try:
        import subprocess
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


_RUNNING_GIT_COMMIT = _resolve_git_commit()


@app.get(f"{settings.API_V1_STR}/health", tags=["Health"])
def health_check():
    from app.services.ai.router import AIRouter, AIMode
    mode = AIRouter.get_execution_mode()
    dep_mode = (getattr(settings, "DEPLOYMENT_MODE", "personal_local") or "personal_local").strip().lower()
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": "1.0.0",
        "phase": "hosted-beta" if dep_mode == "hosted_beta" else "personal-release",
        "git_commit": _RUNNING_GIT_COMMIT,
        "deployment_mode": dep_mode,
        "storage_backend": getattr(settings, "STORAGE_BACKEND", "local"),
        "ai_mode": mode.value,
        "operating_profile": (
            "unavailable"
            if mode == AIMode.UNAVAILABLE
            else getattr(settings, "AI_OPERATING_PROFILE", "unknown")
        ),
        "free_only": bool(getattr(settings, "AI_FREE_ONLY", True)),
    }


def _build_workflow_availability(
    mode: "AIMode",
    live_permitted: bool,
    quota_snap: dict | None = None,
) -> dict:
    from app.services.ai.types import AIMode

    learn_notes_only = bool(getattr(settings, "AI_RESTRICTED_LEARN_NOTES_ONLY", False)) and mode == AIMode.RESTRICTED_DEV_LIVE
    is_unavailable = mode == AIMode.UNAVAILABLE or (mode != AIMode.MOCK and not live_permitted)

    def _quota_block_reason() -> str | None:
        if not quota_snap:
            return None
        if quota_snap["active_concurrent"] >= quota_snap["max_concurrent"]:
            return f"Concurrent limit reached ({quota_snap['active_concurrent']}/{quota_snap['max_concurrent']})."
        if quota_snap["hourly_remaining"] <= 0:
            return f"Hourly local limit reached ({quota_snap['hourly_used']}/{quota_snap['hourly_limit']}). Next slot {quota_snap['next_available_text'] or 'soon'}."
        if quota_snap["daily_ops_remaining"] <= 0:
            return f"Daily local limit reached ({quota_snap['daily_ops_used']}/{quota_snap['daily_ops_limit']}). Next slot {quota_snap['next_available_text'] or 'soon'}."
        if quota_snap["daily_tokens_remaining"] <= 0:
            return f"Daily token ceiling reached ({quota_snap['daily_tokens_used']}/{quota_snap['daily_token_limit']})."
        return None

    q_reason = _quota_block_reason()

    def _evaluate_workflow_tasks(tasks: list) -> tuple[bool, bool, list[str], list[str], dict[str, bool]]:
        """Returns (any_ok, all_ok, authorized_names, restricted_names, per_task_map)."""
        task_names = [t.value for t in tasks]
        if mode == AIMode.MOCK:
            return True, True, task_names, [], {t.value: True for t in tasks}
        if is_unavailable:
            return False, False, [], task_names, {t.value: False for t in tasks}
        from app.services.ai.model_registry import ModelRegistry
        from app.services.ai.router import AIRouter
        from app.services.ai.types import AIOperationContext, AcademicDomain
        env_tier = AIRouter.get_authorization_environment(mode)
        try:
            _, active_model = AIRouter.resolve_provider_and_model()
        except Exception:
            return False, False, [], task_names, {t.value: False for t in tasks}
        info = ModelRegistry.get(active_model)
        if not info:
            return False, False, [], task_names, {t.value: False for t in tasks}
        probe_domain = AcademicDomain(info.allowed_domains[0]) if info.allowed_domains else AcademicDomain.UNKNOWN
        auth_list: list[str] = []
        rest_list: list[str] = []
        per_task: dict[str, bool] = {}
        for t in tasks:
            ctx = AIOperationContext(operation_id="preflight", task=t, academic_domain=probe_domain)
            ok, _ = ModelRegistry.is_eligible_for_context(active_model, ctx, env_tier)
            per_task[t.value] = ok
            if ok:
                auth_list.append(t.value)
            else:
                rest_list.append(t.value)
        return len(auth_list) > 0, len(rest_list) == 0, auth_list, rest_list, per_task

    def _entry(restricted_in_profile: bool, label: str, required_tasks: list | None = None, learn_modes: bool = False) -> dict:
        if is_unavailable:
            return {"status": "provider_unavailable", "can_generate": False, "reason": "AI provider is unavailable or disabled."}
        if restricted_in_profile:
            return {
                "status": "restricted_in_profile",
                "can_generate": False,
                "reason": f"{label} live generation is restricted in this initial personal live profile. Saved resources remain accessible.",
            }
        modes_map: dict[str, bool] | None = None
        if required_tasks:
            any_ok, all_ok, auth_list, rest_list, per_task = _evaluate_workflow_tasks(required_tasks)
            if learn_modes:
                modes_map = {
                    "simple": per_task.get("simple_explanation", False),
                    "detailed": per_task.get("detailed_explanation", False),
                    "custom": per_task.get("alternative_explanation", False),
                    "explain_differently": per_task.get("alternative_explanation", False),
                    "follow_up": per_task.get("follow_up_learning", False),
                }
            if not any_ok:
                return {
                    "status": "restricted_in_profile",
                    "can_generate": False,
                    "reason": f"{label} is not authorized for the active model/tier.",
                    "authorized_tasks": auth_list,
                    "restricted_tasks": rest_list,
                    **({"modes": modes_map} if modes_map is not None else {}),
                }
            if q_reason:
                return {
                    "status": "blocked_local_quota",
                    "can_generate": False,
                    "reason": q_reason,
                    "authorized_tasks": auth_list,
                    "restricted_tasks": rest_list,
                    **({"modes": modes_map} if modes_map is not None else {}),
                }
            if not all_ok:
                return {
                    "status": "partial",
                    "can_generate": True,
                    "reason": f"Partial {label} availability: {', '.join(auth_list)} enabled; {', '.join(rest_list)} not authorized for the active model/tier.",
                    "authorized_tasks": auth_list,
                    "restricted_tasks": rest_list,
                    **({"modes": modes_map} if modes_map is not None else {}),
                }
            return {
                "status": "available",
                "can_generate": True,
                "reason": "Available",
                "authorized_tasks": auth_list,
                "restricted_tasks": rest_list,
                **({"modes": modes_map} if modes_map is not None else {}),
            }
        if q_reason:
            return {"status": "blocked_local_quota", "can_generate": False, "reason": q_reason}
        return {"status": "available", "can_generate": True, "reason": "Available"}

    from app.services.ai.types import EducationalTaskCategory
    return {
        "learn": _entry(
            False,
            "Learn",
            [
                EducationalTaskCategory.SIMPLE_EXPLANATION,
                EducationalTaskCategory.DETAILED_EXPLANATION,
                EducationalTaskCategory.ALTERNATIVE_EXPLANATION,
                EducationalTaskCategory.FOLLOW_UP_LEARNING,
            ],
            learn_modes=True,
        ),
        "notes": _entry(False, "Notes", [EducationalTaskCategory.NOTES_GENERATION]),
        "revision": _entry(learn_notes_only, "Visual Revision", [EducationalTaskCategory.VISUAL_REVISION_GENERATION, EducationalTaskCategory.TARGETED_REVISION]),
        "practice": _entry(learn_notes_only, "Practice & Exam Generation", [EducationalTaskCategory.QUESTION_GENERATION, EducationalTaskCategory.NUMERICAL_QUESTION_GENERATION, EducationalTaskCategory.QUESTION_VALIDATION, EducationalTaskCategory.SUBJECTIVE_ANSWER_EVALUATION]),
        "exam_resources": _entry(learn_notes_only, "Exam Resources AI Extraction", [EducationalTaskCategory.PYQ_EXTRACTION, EducationalTaskCategory.PYQ_ANSWER_GENERATION]),
    }


@app.get(f"{settings.API_V1_STR}/system/ai-status", tags=["System"])
def ai_status():
    from app.services.ai.router import AIRouter
    from app.services.ai.providers.registry import ProviderRegistry
    from app.services.ai.types import AIMode

    mode = AIRouter.get_execution_mode()
    statuses = ProviderRegistry.list_statuses()
    configured_providers = [s.provider_id for s in statuses if s.is_configured]
    enabled_providers = [s.provider_id for s in statuses if s.is_enabled]

    active_provider = "mock"
    active_model = "MockAcademicEngine"
    live_permitted = False

    if mode in (AIMode.LIVE, AIMode.RESTRICTED_DEV_LIVE):
        try:
            active_provider, active_model = AIRouter.resolve_provider_and_model()
            live_permitted = True
        except Exception:
            live_permitted = False
            active_provider = "none"
            active_model = "none"
    elif mode == AIMode.MOCK:
        active_provider = "mock"
        active_model = "MockAcademicEngine"
        live_permitted = False
    else:
        active_provider = "none"
        active_model = "none"
        live_permitted = False

    is_mock = (mode == AIMode.MOCK)
    message = (
        f"Controlled Personal Live AI ({active_provider}: {active_model})"
        if (mode == AIMode.RESTRICTED_DEV_LIVE and live_permitted)
        else (
            f"Connected to Live Cloud AI ({active_provider}: {active_model})"
            if (mode == AIMode.LIVE and live_permitted)
            else (
                "AI generation is currently disabled/unavailable"
                if mode == AIMode.UNAVAILABLE
                else "Running in Demo / Mock AI Mode (Configure cloud provider API keys in .env for live AI)"
            )
        )
    )

    effective_profile = (
        "safe_mock"
        if is_mock
        else (
            "unavailable"
            if mode == AIMode.UNAVAILABLE
            else getattr(settings, "AI_OPERATING_PROFILE", mode.value)
        )
    )

    return {
        "provider": active_provider,
        "is_mock": is_mock,
        "model": active_model,
        "mode": mode.value,
        "operating_profile": effective_profile,
        "free_first_enabled": getattr(settings, "AI_FREE_ONLY", True),
        "live_generation_permitted": live_permitted,
        "restricted_learn_notes_only": bool(getattr(settings, "AI_RESTRICTED_LEARN_NOTES_ONLY", False)) and mode == AIMode.RESTRICTED_DEV_LIVE,
        "workflow_availability": _build_workflow_availability(mode, live_permitted, None),
        "configured_providers": configured_providers,
        "enabled_providers": enabled_providers,
        "providers_detail": [s.model_dump() for s in statuses],
        "message": message,
    }


@app.get(f"{settings.API_V1_STR}/system/ai-quota", tags=["System"])
def ai_quota_status(
    student: Student = Depends(get_current_student),
    session: Session = Depends(get_session),
):
    """Returns mode-aware local quota telemetry and task-specific workflow availability."""
    from app.services.ai.quota_manager import AIQuotaManager
    from app.services.ai.router import AIRouter
    from app.services.ai.types import AIMode

    base = ai_status()
    mode = AIRouter.get_execution_mode()
    live_permitted = bool(base.get("live_generation_permitted"))
    snap = AIQuotaManager.get_student_quota_snapshot(session, student.id)
    active_ops = AIQuotaManager.get_active_operations_detail(session, student.id)
    providers_quota = AIQuotaManager.get_providers_quota_telemetry(session)
    return {
        "mode": base["mode"],
        "operating_profile": base["operating_profile"],
        "is_mock": base["is_mock"],
        "provider": base["provider"],
        "model": base["model"],
        "free_first_enabled": base["free_first_enabled"],
        "live_generation_permitted": live_permitted,
        "restricted_learn_notes_only": base["restricted_learn_notes_only"],
        "enabled_providers": base["enabled_providers"],
        "configured_providers": base["configured_providers"],
        "quota": snap,
        "providers_quota": providers_quota,
        "active_operations": active_ops,
        "workflow_availability": _build_workflow_availability(mode, live_permitted, snap),
        "disclaimer": "Local application safety ceilings and locally measured provider telemetry; does not reflect external account balances.",
    }

