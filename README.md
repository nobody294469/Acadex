<p align="left">
  <img src="docs/assets/acadex-wordmark.svg" alt="Acadex — Your personal academic workspace." width="360" />
</p>

# Acadex

**Your personal academic workspace.**

> **Status:** Personal-use release (`v1.0.0-rc.1`) on `feature/free-ai-expansion` — verified for local single-user academic study; not yet certified for public multi-tenant hosted deployment.  
> **Repository:** `nobody294469/Acadex` · **License:** Pending selection.

**Acadex** is a personal AI-powered academic workspace combining syllabus-based learning, source-grounded studying, examination preparation, visual revision, and personalized academic intelligence around a persistent `Course -> Unit -> Topic` curriculum hierarchy.

---

## Screenshots

| Home & Course Dashboard | Course Overview & Personalized Profile |
| :---: | :---: |
| ![Acadex Dashboard](docs/assets/screenshots/acadex-dashboard.png) | ![Acadex Course Overview](docs/assets/screenshots/acadex-course-overview.png) |

| Interactive Source-Grounded Academic Assistant |
| :---: |
| ![Acadex Academic Assistant](docs/assets/screenshots/acadex-assistant.png) |

---

## Architecture

```mermaid
flowchart LR
  UI["React 19 + TypeScript + Vite<br/>(Figtree, Source Serif 4, KaTeX, 5 Themes)"] --> API["FastAPI REST API<br/>(JWT Auth, Ownership Isolation)"]
  API --> Services["Domain Services<br/>(Learn, Notes, Revision, Practice, PYQs, Assistant, Dashboard)"]
  Services --> DB["SQLite + FTS5 BM25<br/>(SQLModel + Alembic 0001-0015)"]
  Services --> Storage["Local File Storage<br/>(PDF, PPTX, DOCX + Pillow/pypdfium2)"]
  Services --> AICtrl["AI Execution Controller<br/>(Free-Only Policy, Quota, Cooldowns, Domain Routing)"]
  AICtrl --> Providers["Authorized Free-Tier Providers<br/>(Gemini Primary, Domain-Scoped Groq, Async OpenRouter)"]
```

## Implemented Capabilities (Personal V1)

- **Syllabus-Anchored Curriculum:** Import, parse, edit, reorder, and confirm `Course -> Unit -> Topic` syllabi.
- **Source-Grounded Learning (`PDF`, `PPTX`, `DOCX`):** Local extraction with page/slide/section locators, repeated-logo filtering, SQLite FTS5 BM25 retrieval with informativeness ranking, three grounding modes (`syllabus_only`, `selected_sources`, `syllabus_plus_selected_sources`), untrusted-source prompt boundaries, and clickable `[S...-P...]` citations across **Learn**, **Notes**, **Visual Revision**, and **Practice**.
- **Interactive Academic Assistant:** Persistent course-, unit-, topic-, and page-scoped tutor with bounded conversation history + compact summary, verified learning-profile context, and selective multimodal PDF visual analysis (`Pillow` + `pypdfium2`).
- **Assessment Integrity & Mistake Recovery:** Configurable timed mock examinations with deterministic rubric-sum enforcement, automatic **Mistake Bank** and **Weak Areas** diagnostics, spaced-revision triggers, and one-click **Targeted Practice Focus** (`Weak Topics`, `Mistake Topics`, `Unassessed Topics`, `Due for Revision`).
- **Evidence-Based Learning Profile:** Separately tracks content generation, studied status, and verified assessment proficiency (`unassessed`, `insufficient_evidence`, `assessed`) without fabricating mastery percentages, while excluding invalid historical mock records.
- **Exam Resources (PYQs):** Past-paper question extraction, syllabus topic mapping, and suggested answers.
- **Academic Reading Experience:** Figtree UI typography, Source Serif 4 academic typography, local KaTeX math rendering, academic text-size controls (`16px`–`22px`), and Parchment, Midnight, Forest, Sepia, and Lavender themes.

### Personal V1 vs. Hosted Multi-User Beta Readiness

| Scope | Status |
| :--- | :--- |
| Local single-user study workspace (`personal_local`: `SQLite`, `uploads/`, `safe_mock` & free-tier live AI) | **Completed & verified** |
| Hosted Beta Readiness (`hosted_beta` on `feature/hosted-beta`: PostgreSQL + native FTS, `SupabaseStorageBackend`, invite-only 18+ auth, Fernet BYOK, per-user/global quotas, `/admin`, `/welcome`, `/privacy`, `/terms`, `render.yaml`, `_redirects`) | **Implemented & locally verified** *(Postgres DDL & Supabase Storage tested via offline mocks/dialect compilation; live cloud provisioning pending — see [HOSTED_DEPLOYMENT.md](docs/HOSTED_DEPLOYMENT.md))* |

---

## Multi-Provider AI Routing & Quota Safeguards

Acadex enforces strict zero-cost operation (`AI_FREE_ONLY=true`, `AI_MAX_RETRIES=0`, `MAX_CONCURRENT_OPS_PER_STUDENT=1`):
- **`safe_mock`:** Deterministic local mock provider for offline testing and UI verification (zero external network calls).
- **`restricted_multi_provider_live`:** Free-tier `gemini-3.5-flash-lite` primary (with multimodal PDF image support), `groq:openai/gpt-oss-120b` scoped to `algorithms`/`mathematics`/`computer_science`, and async-only `openrouter` free tier.
- **Lifecycle & Budget Integrity:** Tracks `AIOperation` call/token reservations, enforces per-student hourly/daily limits, recovers interrupted `in_progress` operations on startup, and never silently falls back to mock mode when live AI is configured.

## Technology Stack

- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS, TanStack Query, Zustand, KaTeX, Lucide Icons
- **Backend:** FastAPI, SQLModel, SQLite (FTS5), Alembic (`0001`–`0015`), Pydantic v2, `pypdf`, `python-docx`, `Pillow`, `pypdfium2`

---

## Installation & Quick Start

```powershell
# 1. Configure environment (keep AI_MODE=mock for offline dev/testing)
Copy-Item .env.example .env

# 2. Initialize backend & SQLite database
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head

# 3. Install frontend dependencies
cd ..\frontend
npm install

# 4. Start locally (Safe Mock or Restricted Free Live AI)
cd ..
.\scripts\start_local_v1.ps1 -Profile safe_mock
# Or with free-tier live AI:
.\scripts\start_local_v1.ps1 -Profile restricted_multi_provider_live

# Verify running version & operating profile:
# http://127.0.0.1:8000/api/health
# Open UI:
# http://localhost:5173

# Hot-safe SQLite backup & clean shutdown:
.\scripts\backup_study_db.ps1
.\scripts\stop_local_v1.ps1
```

## Verification Summary

- **Backend Automated Suite:** `405 passed, 0 failed` (`pytest backend/tests -q --tb=short`), covering syllabus ingestion, source-grounded generation & citation validation, FTS5 retrieval, rubric integrity, mistake recovery, learning profile isolation, PDF image/vector extraction, and course deletion cascades.
- **Frontend Static Checks:** `oxlint` (`0 warnings, 0 errors`), `tsc -b` (`0 errors`), `vite build` (`0 errors`).
- **Browser Verification:** Automated Playwright checks across light/dark themes, Course Overview, Targeted Practice, Mistake Bank, Study Materials, and Academic Assistant (`0 console errors, 0 page errors`).
- **Live Free-Tier Verification:** Representative grounded Learn, Notes, Academic Assistant, and multimodal PDF Page 18 image workflows verified against `gemini-3.5-flash-lite`.

## Privacy, Security & Known Limitations

- **Local-First Privacy:** Student profiles, syllabi, notes, conversations, and assessments stay in local `backend/study.db`, and uploaded files stay in `uploads/` (with path-traversal checks). Credentials, databases, and personal documents are excluded via `.gitignore`. See [SECURITY.md](SECURITY.md).
- **Known Limitations:** Designed for local personal use (not certified for public multi-tenant hosting). Live generation depends on free-tier provider availability (e.g., transient Gemini `503` demand spikes); source-grounded Visual Revision and Practice remain offline-verified rather than live-verified under the latest consolidation checkpoint.

## Documentation

- [docs/FEATURES.md](docs/FEATURES.md) · [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/AI_INFRASTRUCTURE.md](docs/AI_INFRASTRUCTURE.md)
- [docs/SETUP.md](docs/SETUP.md) · [docs/DATABASE.md](docs/DATABASE.md) · [docs/TESTING.md](docs/TESTING.md)
- [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) · [docs/ROADMAP.md](docs/ROADMAP.md)
- [PROJECT_STATUS.md](PROJECT_STATUS.md) · [CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md)
