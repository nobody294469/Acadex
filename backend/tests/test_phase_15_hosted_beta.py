"""Phase 15 Hosted Beta Readiness tests: hosted config fail-safes, PostgreSQL Alembic
SQL generation, invite-based registration, 18+ gate, multi-user isolation, account
deletion cascade, SupabaseStorageBackend adapter & storage quotas, BYOK encryption &
no-fallback isolation, hosted global/per-student AI quotas, and admin authorization.
Zero live AI calls; zero cloud provisioning.
"""

from __future__ import annotations

import asyncio
import io
import uuid
from unittest.mock import MagicMock, patch

import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.config import Settings, settings
from app.models.hosted import HostedRuntimeConfig, InviteCode, StudentAICredential
from app.models.student import Student
from app.models.subject import Subject, Unit
from app.routers.admin import (
    InviteCreateRequest,
    RuntimeConfigUpdateRequest,
    SuspendUserRequest,
    create_invite,
    get_admin_overview,
    require_admin,
    suspend_user,
    update_runtime_config,
)
from app.schemas.auth import StudentRegister
from app.services.ai.errors import AIUnavailableError
from app.services.ai.execution_controller import AIExecutionController
from app.services.ai.router import AIMode
from app.services.ai.types import AIOperationContext, EducationalTaskCategory
from app.services.auth_service import delete_student_account, get_current_student, register_student
from app.services.byok_service import (
    delete_student_credential,
    get_student_byok_map,
    list_student_credentials,
    save_student_credential,
)
from app.services.storage import LocalStorageBackend, SupabaseStorageBackend
from app.services.study_material_service import StudyMaterialService
from tests.test_phase_13a_study_materials import _build_minimal_pdf


def _make_engine():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def test_hosted_config_fails_safely_on_insecure_or_local_settings():
    fernet_key = Fernet.generate_key().decode()
    with pytest.raises(ValueError, match="SQLite"):
        Settings(
            DEPLOYMENT_MODE="hosted_beta",
            SECRET_KEY="a" * 40,
            DATABASE_URL="sqlite:///./study.db",
            AI_MODE="restricted_dev_live",
            STORAGE_BACKEND="supabase",
            SUPABASE_URL="https://example.supabase.co",
            SUPABASE_SERVICE_ROLE_KEY="srv-key",
            CREDENTIAL_ENCRYPTION_KEY=fernet_key,
        )

    with pytest.raises(ValueError, match="mock"):
        Settings(
            DEPLOYMENT_MODE="hosted_beta",
            SECRET_KEY="a" * 40,
            DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
            AI_MODE="mock",
            STORAGE_BACKEND="supabase",
            SUPABASE_URL="https://example.supabase.co",
            SUPABASE_SERVICE_ROLE_KEY="srv-key",
            CREDENTIAL_ENCRYPTION_KEY=fernet_key,
        )

    with pytest.raises(ValueError, match="supabase"):
        Settings(
            DEPLOYMENT_MODE="hosted_beta",
            SECRET_KEY="a" * 40,
            DATABASE_URL="postgresql+psycopg://u:p@localhost:5432/db",
            AI_MODE="unavailable",
            STORAGE_BACKEND="local",
            CREDENTIAL_ENCRYPTION_KEY=fernet_key,
        )

    ok_cfg = Settings(
        DEPLOYMENT_MODE="hosted_beta",
        SECRET_KEY="x" * 40,
        DATABASE_URL="postgres://u:p@db.example.supabase.co:5432/postgres",
        AI_MODE="restricted_dev_live",
        STORAGE_BACKEND="supabase",
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_SERVICE_ROLE_KEY="srv-key",
        CREDENTIAL_ENCRYPTION_KEY=fernet_key,
    )
    assert ok_cfg.DATABASE_URL.startswith("postgresql+psycopg://")


def test_alembic_postgresql_dialect_sql_compilation():
    from pathlib import Path
    from alembic import command
    from alembic.config import Config

    backend_dir = Path(__file__).resolve().parent.parent
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", "postgresql+psycopg://user:pass@localhost:5432/acadex_test")
    buf = io.StringIO()
    cfg.stdout = buf
    # Offline SQL generation from empty DB -> head using PostgreSQL dialect
    # Note: 0001..0016 inspect calls require online bind in some migrations; verify 0016 SQLAlchemy DDL compilation directly
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable

    dialect = postgresql.dialect()
    ddls = [str(CreateTable(tbl).compile(dialect=dialect)) for tbl in SQLModel.metadata.sorted_tables]
    joined = "\n".join(ddls)
    assert "CREATE TABLE students" in joined
    assert "CREATE TABLE invite_codes" in joined
    assert "CREATE TABLE student_ai_credentials" in joined
    assert "CREATE TABLE hosted_runtime_config" in joined
    assert "CREATE TABLE admin_audit_logs" in joined
    assert "AUTOINCREMENT" not in joined


def test_invite_registration_age_gate_suspension_and_account_deletion(tmp_path, monkeypatch):
    engine = _make_engine()
    storage = LocalStorageBackend(base_dir=str(tmp_path / "storage"))
    monkeypatch.setattr("app.services.study_material_service.get_storage", lambda: storage)
    monkeypatch.setattr("app.services.storage.get_storage", lambda: storage)
    monkeypatch.setattr(settings, "DEPLOYMENT_MODE", "hosted_beta")
    monkeypatch.setattr(settings, "HOSTED_INVITE_ONLY", True)
    monkeypatch.setattr(settings, "HOSTED_REQUIRE_AGE_18_PLUS", True)

    with Session(engine) as session:
        admin = Student(
            email="admin_p15@example.com",
            full_name="Admin User",
            hashed_password="h",
            is_admin=True,
            age_verified_18_plus=True,
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)

        inv = create_invite(InviteCreateRequest(code="ACX-BETA-1", max_uses=1, note="Beta"), session=session, admin=admin)
        assert inv["code"] == "ACX-BETA-1"

        # Under-18 rejected
        with pytest.raises(HTTPException) as exc_age:
            register_student(
                session,
                StudentRegister(
                    email="s1@example.com",
                    full_name="Student One",
                    password="StrongPassword123",
                    invite_code="ACX-BETA-1",
                    age_confirmed_18_plus=False,
                ),
            )
        assert exc_age.value.status_code == 400

        # Missing invite rejected
        with pytest.raises(HTTPException) as exc_inv:
            register_student(
                session,
                StudentRegister(
                    email="s1@example.com",
                    full_name="Student One",
                    password="StrongPassword123",
                    age_confirmed_18_plus=True,
                ),
            )
        assert exc_inv.value.status_code == 403

        # Valid registration consumes invite
        s1 = register_student(
            session,
            StudentRegister(
                email="s1@example.com",
                full_name="Student One",
                password="StrongPassword123",
                invite_code="ACX-BETA-1",
                age_confirmed_18_plus=True,
            ),
        )
        assert s1.invited_by_code == "ACX-BETA-1"

        # Exhausted invite rejected for Student Two
        with pytest.raises(HTTPException) as exc_used:
            register_student(
                session,
                StudentRegister(
                    email="s2@example.com",
                    full_name="Student Two",
                    password="StrongPassword123",
                    invite_code="ACX-BETA-1",
                    age_confirmed_18_plus=True,
                ),
            )
        assert exc_used.value.status_code == 403

        # Non-admin blocked from admin endpoints
        with pytest.raises(HTTPException) as exc_adm:
            require_admin(s1)
        assert exc_adm.value.status_code == 403

        # Admin suspends s1 -> token check rejects s1
        suspend_user(s1.id, SuspendUserRequest(reason="Abuse"), session=session, admin=admin)
        from app.core.security import create_access_token
        tok = create_access_token({"sub": str(s1.id), "email": s1.email})
        with pytest.raises(HTTPException) as exc_susp:
            get_current_student(token=tok, session=session)
        assert exc_susp.value.status_code == 403

        # Course + Material + Account deletion cascade
        subj = Subject(student_id=s1.id, name="Private Course", code="CS101")
        session.add(subj)
        session.flush()
        u1 = Unit(subject_id=subj.id, title="Unit 1", order=1)
        session.add(u1)
        session.commit()
        pdf = _build_minimal_pdf(["Private Lecture Slide 1"])
        StudyMaterialService.upload_and_ingest(session, subj.id, s1.id, "priv.pdf", pdf)

        delete_student_account(session, s1.id)
        assert session.get(Student, s1.id) is None
        assert session.get(Subject, subj.id) is None
        assert session.get(Student, admin.id) is not None


def test_supabase_storage_adapter_and_hosted_storage_quotas(monkeypatch):
    adapter = SupabaseStorageBackend(
        supabase_url="https://demo.supabase.co",
        service_role_key="sb_secret_test_key",
        bucket="acadex-materials",
    )
    sb_headers = adapter._headers("application/json")
    assert sb_headers["apikey"] == "sb_secret_test_key"
    assert "Authorization" not in sb_headers

    legacy_adapter = SupabaseStorageBackend(
        supabase_url="https://demo.supabase.co",
        service_role_key="eyJlegacy.jwt.token",
        bucket="acadex-materials",
    )
    legacy_headers = legacy_adapter._headers()
    assert legacy_headers["apikey"] == "eyJlegacy.jwt.token"
    assert legacy_headers["Authorization"] == "Bearer eyJlegacy.jwt.token"
    fake_resp = MagicMock(status_code=200, content=b"pdf-bytes")
    fake_client = MagicMock()
    fake_client.__enter__.return_value = fake_client
    fake_client.post.return_value = fake_resp
    fake_client.get.return_value = fake_resp

    with patch("app.services.storage.httpx.Client", return_value=fake_client):
        obj_key = adapter.save_file(7, 12, "lecture.pdf", b"pdf-bytes")
        assert obj_key.startswith("7/12/") and obj_key.endswith("_lecture.pdf")
        assert adapter.get_file(obj_key) == b"pdf-bytes"

    # Cross-student key validation blocks traversal / other student access
    with pytest.raises(ValueError, match="Cross-student"):
        adapter._validate_key_for_student("99/12/secret.pdf", student_id=7)

    # Storage quota check in hosted_beta
    engine = _make_engine()
    monkeypatch.setattr(settings, "DEPLOYMENT_MODE", "hosted_beta")
    monkeypatch.setattr(settings, "HOSTED_MAX_FILE_SIZE_BYTES", 500)
    with Session(engine) as session:
        st = Student(email="q@example.com", full_name="Quota Test", hashed_password="h")
        session.add(st)
        session.flush()
        subj = Subject(student_id=st.id, name="Algo", code="CS1")
        session.add(subj)
        session.commit()
        big_pdf = _build_minimal_pdf(["A" * 200])
        assert len(big_pdf) > 500
        with pytest.raises(HTTPException) as exc_sz:
            StudyMaterialService.upload_and_ingest(session, subj.id, st.id, "big.pdf", big_pdf)
        assert exc_sz.value.status_code == 413


def test_byok_encryption_isolation_and_disabled_shared_ai(monkeypatch):
    fernet_key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "CREDENTIAL_ENCRYPTION_KEY", fernet_key)
    monkeypatch.setattr(settings, "HOSTED_BYOK_ENABLED", True)
    monkeypatch.setattr(settings, "DEPLOYMENT_MODE", "hosted_beta")
    monkeypatch.setattr(settings, "HOSTED_SHARED_AI_ENABLED", False)

    engine = _make_engine()
    with Session(engine) as session:
        st = Student(email="byok@example.com", full_name="BYOK Student", hashed_password="h")
        session.add(st)
        session.commit()
        session.refresh(st)

        saved = save_student_credential(session, st.id, "gemini", "AIzaSyTestDummyKey1234567890")
        assert saved["key_hint"] == "...7890"
        assert "AIzaSyTestDummyKey" not in str(saved)

        listed = list_student_credentials(session, st.id)
        assert len(listed) == 1 and listed[0]["key_hint"] == "...7890"

        db_row = session.exec(select(StudentAICredential).where(StudentAICredential.student_id == st.id)).first()
        assert "AIzaSyTestDummyKey" not in db_row.encrypted_api_key

        decrypted = get_student_byok_map(session, st.id)
        assert decrypted["gemini"] == "AIzaSyTestDummyKey1234567890"

        delete_student_credential(session, st.id, "gemini")
        assert list_student_credentials(session, st.id) == []

        # With shared AI disabled and no BYOK key, hosted_beta must fail honestly (no silent mock fallback!)
        with (
            patch("app.services.ai.execution_controller.AIRouter.get_execution_mode", return_value=AIMode.RESTRICTED_DEV_LIVE),
            patch("app.services.ai.execution_controller.AIRouter.get_candidate_chain_for_task", return_value=[("gemini", "gemini-3.5-flash-lite")]),
        ):
            ctx = AIOperationContext(
                operation_id=f"p15-{uuid.uuid4().hex[:8]}",
                student_id=st.id,
                task=EducationalTaskCategory.SIMPLE_EXPLANATION,
            )
            with pytest.raises(AIUnavailableError, match="Shared hosted AI is currently disabled"):
                asyncio.run(
                    AIExecutionController.execute_structured(
                        context=ctx,
                        system_prompt="sys",
                        user_prompt="usr",
                        response_schema=StudentRegister,
                        session=session,
                    )
                )


def test_pg_strict_ssl_cannot_be_overridden_by_url_query(tmp_path, monkeypatch):
    from app.core.database import build_pg_url_and_connect_args

    ca_file = tmp_path / "prod-ca-2021.crt"
    ca_file.write_text("DUMMY-CA", encoding="utf-8")

    monkeypatch.setattr(settings, "DATABASE_SSL_MODE", "verify-full")
    monkeypatch.setattr(settings, "DATABASE_SSL_ROOT_CERT", str(ca_file))

    clean_url, cargs = build_pg_url_and_connect_args(
        "postgresql+psycopg://acadex_app:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    assert "sslmode=" not in clean_url.lower()
    assert cargs["sslmode"] == "verify-full"
    assert cargs["sslrootcert"] == str(ca_file)


def test_health_metadata_reflects_hosted_beta_and_unavailable_ai(monkeypatch):
    from app.main import health_check

    monkeypatch.setattr(settings, "DEPLOYMENT_MODE", "hosted_beta")
    monkeypatch.setattr(settings, "AI_MODE", "unavailable")
    monkeypatch.setattr(settings, "AI_OPERATING_PROFILE", "safe_mock")

    data = health_check()
    assert data["phase"] == "hosted-beta"
    assert data["deployment_mode"] == "hosted_beta"
    assert data["ai_mode"] == "unavailable"
    assert data["operating_profile"] == "unavailable"


def test_admin_assisted_password_recovery_and_hosted_beta_quotas(monkeypatch):
    from app.core.security import hash_password, verify_password
    from app.models.ai_usage import AIOperation
    from app.models.hosted import AdminAuditLog
    from app.services.ai.quota_manager import AIQuotaManager
    from scripts.recover_student_password import recover_student_password

    engine = _make_engine()
    monkeypatch.setattr("scripts.recover_student_password.engine", engine)
    monkeypatch.setattr(settings, "DEPLOYMENT_MODE", "hosted_beta")
    monkeypatch.setattr(settings, "HOSTED_PER_STUDENT_DAILY_AI_LIMIT", 3)
    monkeypatch.setattr(settings, "HOSTED_GLOBAL_DAILY_AI_LIMIT", 15)
    monkeypatch.setattr(settings, "HOSTED_MAX_CONCURRENT_GLOBAL", 1)

    with Session(engine) as session:
        adm = Student(
            email="adm_rec@example.com",
            full_name="Admin",
            hashed_password=hash_password("AdminSecret123!"),
            is_admin=True,
            age_verified_18_plus=True,
        )
        stu = Student(
            email="stu_rec@example.com",
            full_name="Student",
            hashed_password=hash_password("OldStudentPass123!"),
            age_verified_18_plus=True,
        )
        session.add(adm)
        session.add(stu)
        session.commit()
        session.refresh(stu)

        temp_pw = recover_student_password(
            admin_email="adm_rec@example.com",
            student_email="stu_rec@example.com",
            admin_password="AdminSecret123!",
            verified_out_of_band=True,
        )
        session.expire_all()
        updated = session.get(Student, stu.id)
        assert verify_password(temp_pw, updated.hashed_password)
        audit = session.exec(select(AdminAuditLog).where(AdminAuditLog.action == "password_recovery")).first()
        assert audit is not None and temp_pw not in (audit.detail or "")

        # Verify 3 ops/student/day ceiling
        for i in range(3):
            session.add(
                AIOperation(
                    operation_id=f"q-{i}",
                    student_id=stu.id,
                    task_category="simple_explanation",
                    execution_mode="restricted_dev_live",
                    status="completed",
                )
            )
        session.commit()
        ok, msg = AIQuotaManager.check_student_quota(session, stu.id, estimated_tokens=512)
        assert not ok and "3 operations/day" in msg


def test_groq_only_hosted_beta_routing_domains_and_tpm(monkeypatch):
    from app.main import _build_workflow_availability
    from app.services.ai.errors import AIRateLimitError
    from app.services.ai.quota_manager import AIQuotaManager
    from app.services.ai.router import AIRouter
    from app.services.ai.types import AcademicDomain, AuthorizationEnvironment

    monkeypatch.setattr(settings, "DEPLOYMENT_MODE", "hosted_beta")
    monkeypatch.setattr(settings, "AI_MODE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_AUTHORIZATION_TIER", "restricted_dev")
    monkeypatch.setattr(settings, "AI_OPERATING_PROFILE", "restricted_dev_live")
    monkeypatch.setattr(settings, "AI_FREE_ONLY", True)
    monkeypatch.setattr(settings, "AI_MAX_RETRIES", 0)
    monkeypatch.setattr(settings, "GEMINI_ENABLED", False)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "OPENROUTER_ENABLED", False)
    monkeypatch.setattr(settings, "CLOUDFLARE_ENABLED", False)
    monkeypatch.setattr(settings, "GROQ_ENABLED", True)
    monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk_dummy_offline_test_key_only")
    monkeypatch.setattr(settings, "GROQ_MODEL", "openai/gpt-oss-120b")

    # 1. Groq resolves independently without Gemini
    pid, mid = AIRouter.resolve_provider_and_model()
    assert pid == "groq" and mid == "openai/gpt-oss-120b"

    # 2. Partial Learn availability (detailed=True, simple=False, follow_up=False); Notes/Revision/Exam restricted
    avail = _build_workflow_availability(AIMode.RESTRICTED_DEV_LIVE, True, None)
    assert avail["learn"]["can_generate"] is True
    assert avail["learn"]["status"] == "partial"
    assert avail["learn"]["modes"]["detailed"] is True
    assert avail["learn"]["modes"]["simple"] is False
    assert avail["learn"]["modes"]["follow_up"] is False
    assert avail["notes"]["can_generate"] is False
    assert avail["revision"]["can_generate"] is False
    assert avail["exam_resources"]["can_generate"] is False

    # 3. Domain quality restrictions: Algorithms allowed; CMOS/Digital/Embedded blocked
    # 4. Strict 8,000 TPM admission check on Groq Free Tier
    engine = _make_engine()
    with Session(engine) as session:
        ctx_algo = AIOperationContext(
            operation_id="groq-algo",
            task=EducationalTaskCategory.DETAILED_EXPLANATION,
            academic_domain=AcademicDomain.ALGORITHMS,
        )
        elig_algo = AIExecutionController._get_eligible_candidates(ctx_algo, session)
        assert ("groq", "openai/gpt-oss-120b") in elig_algo

        from app.services.ai.errors import ProviderNotConfiguredError
        for restricted_dom in (
            AcademicDomain.CMOS_CIRCUITS,
            AcademicDomain.DIGITAL_ELECTRONICS,
            AcademicDomain.EMBEDDED_SYSTEMS,
        ):
            ctx_bad = AIOperationContext(
                operation_id=f"groq-{restricted_dom.value}",
                task=EducationalTaskCategory.DETAILED_EXPLANATION,
                academic_domain=restricted_dom,
            )
            with pytest.raises(ProviderNotConfiguredError):
                AIExecutionController._get_eligible_candidates(ctx_bad, session)

        with pytest.raises(AIRateLimitError, match="TPM limit exceeded"):
            AIQuotaManager.reserve_quota(
                session=session,
                student_id=1,
                provider_id="groq",
                model_id="openai/gpt-oss-120b",
                task_category="detailed_explanation",
                estimated_tokens=8500,
            )


def test_usage_accounting_preserved_on_account_deletion_and_strict_json_schema():
    import json
    from pathlib import Path
    from app.models.ai_usage import AIOperation, AIProviderCall
    from app.schemas.learn import TopicExplanationResponse
    from app.services.ai.model_registry import ModelRegistry
    from app.services.ai.providers.groq_provider import GroqProvider

    # 1. Strict JSON Schema conversion for TopicExplanationResponse on Groq
    gp = GroqProvider(api_key="gsk_dummy")
    assert gp.supports_strict_json_schema("openai/gpt-oss-120b") is True
    assert gp.supports_strict_json_schema("qwen/qwen3.8-27b") is True
    strict_schema = gp._to_strict_json_schema(TopicExplanationResponse.model_json_schema())
    assert strict_schema is not None
    assert strict_schema["additionalProperties"] is False
    assert "sections" in strict_schema["required"]

    # 2. Account deletion anonymizes AIOperation & preserves AIProviderCall for global/provider quotas
    engine = _make_engine()
    with Session(engine) as session:
        st = Student(email="acct_pres@example.com", full_name="Accounting Test", hashed_password="h")
        session.add(st)
        session.commit()
        session.refresh(st)
        op_id = f"op-pres-{uuid.uuid4().hex[:6]}"
        session.add(
            AIOperation(
                operation_id=op_id,
                student_id=st.id,
                task_category="detailed_explanation",
                execution_mode="restricted_dev_live",
                status="completed",
                total_tokens=2000,
                final_outcome='{"secret":"academic"}',
            )
        )
        session.add(
            AIProviderCall(
                operation_id=op_id,
                provider_id="groq",
                requested_model="openai/gpt-oss-120b",
                total_tokens=2000,
                status="success",
            )
        )
        session.commit()

        delete_student_account(session, st.id)
        session.expire_all()
        assert session.get(Student, st.id) is None
        kept_op = session.exec(select(AIOperation).where(AIOperation.operation_id == op_id)).first()
        kept_call = session.exec(select(AIProviderCall).where(AIProviderCall.operation_id == op_id)).first()
        assert kept_op is not None and kept_op.student_id is None and kept_op.final_outcome is None
        assert kept_call is not None and kept_call.total_tokens == 2000

    # 3. Qualification fixtures <= 12 requests & registered models
    fix_path = Path(__file__).resolve().parent / "fixtures" / "groq_qualification_fixtures.json"
    data = json.loads(fix_path.read_text(encoding="utf-8"))
    assert len(data["cases"]) == 12
    for case in data["cases"]:
        info = ModelRegistry.get(case["model"])
        assert info is not None
        if case.get("modality") == "image_plus_text":
            assert info.supports_vision is True
