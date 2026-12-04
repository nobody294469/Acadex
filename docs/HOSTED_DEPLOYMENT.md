# Acadex Hosted Beta Deployment Guide (₹0 Free-Tier Stack)

> **Status:** Deployment-ready configuration prepared on `feature/hosted-beta`. No cloud resources have been provisioned yet.

## 1. Free-Tier Architecture
- **Frontend:** Cloudflare Pages (React/Vite static build, unlimited bandwidth, 500 builds/month, no credit card required).
  - Build command: `npm run build` (from `frontend/`)
  - Output directory: `dist`
  - Environment variable: `VITE_API_URL=https://<your-render-service>.onrender.com/api`
- **Backend:** Render Free Web Service (`render.yaml`, 512 MB RAM, 0.1 CPU, 750 hours/month, stateless disk, 15-min idle spin-down / ~60s cold start, no credit card required).
- **Database & Private Storage:** Supabase Free (500 MB PostgreSQL + 1 GB private Storage bucket `acadex-materials` + 10 GB/month bandwidth; pauses after 7 days of low activity with data preserved).

## 2. Setup Steps (When Ready to Deploy)
1. **Supabase:** Create a free project, copy the PostgreSQL connection string (`postgresql+psycopg://...`) and `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`, and create a **private** Storage bucket named `acadex-materials`.
2. **Generate Secrets Locally:**
   - `SECRET_KEY`: 64-char random hex string.
   - `CREDENTIAL_ENCRYPTION_KEY`: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
3. **Render Backend:** Deploy `acadex-backend` from `render.yaml`, set the secret env vars (`SECRET_KEY`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `CREDENTIAL_ENCRYPTION_KEY`, `BACKEND_CORS_ORIGINS`), and verify `GET /api/health` returns `deployment_mode: "hosted_beta"`.
4. **Bootstrap First Admin & Invite Code:** Create your admin account or run a one-off DB update (`UPDATE students SET is_admin = true WHERE email = '...';`), then create invite codes via `/admin`.
5. **Cloudflare Pages Frontend:** Connect `nobody294469/Acadex` (`feature/hosted-beta`), set `VITE_API_URL`, and deploy.

## 3. Rollback, Backups & Emergency Shutdown
- **Emergency AI / Upload / Registration Disable:** Toggle `shared_ai_enabled`, `uploads_enabled`, or `registration_enabled` immediately in `/admin` (`PATCH /api/admin/runtime-config`).
- **Dedicated Free-Only Gemini Project (When Activating Shared AI):** Create a dedicated Google Cloud / AI Studio project **with no billing account linked**, generate a project-scoped `GEMINI_API_KEY`, set `AI_MODE=restricted_dev_live`, `AI_AUTHORIZATION_TIER=restricted_dev`, `AI_OPERATING_PROFILE=restricted_dev_live`, `GEMINI_ENABLED=true`, `GEMINI_MODEL=gemini-3.5-flash-lite`, `HOSTED_SHARED_AI_ENABLED=true`, `HOSTED_BYOK_ENABLED=false`, and ceilings `HOSTED_PER_STUDENT_DAILY_AI_LIMIT=3`, `HOSTED_GLOBAL_DAILY_AI_LIMIT=15`, `HOSTED_MAX_CONCURRENT_GLOBAL=1`.
- **Account Recovery (No Self-Service Email Reset):** Self-service email password reset is unavailable. After verifying a student's identity out-of-band, an administrator runs `python -m scripts.recover_student_password --admin-email <admin> --student-email <student>` from `backend/` with `ACADEX_ENV_FILE` set.
- **Rollback:** Re-deploy the prior commit in Render and Cloudflare Pages; Alembic migrations are backward-reversible via `alembic downgrade -1`.
- **Database Backup:** Use Supabase Dashboard backups or `pg_dump "$DATABASE_URL" > acadex_backup.sql` (stored strictly offline, never in Git).
