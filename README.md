<p align="left">
  <img src="docs/assets/acadex-wordmark.svg" alt="Acadex — Your personal academic workspace." width="360" />
</p>

# Acadex

**Your personal academic workspace.**

> **Status:** Personal-use release (`v1.0.0-rc.1`) on `feature/free-ai-expansion` — local-first and ready for personal academic use; not certified for public multi-tenant production deployment.  
> **Repository:** Private (`nobody294469/Acadex`) · **License:** Pending final license selection.

**Acadex** is a personal AI-powered academic workspace combining syllabus-based learning, source-grounded studying, examination preparation, visual revision, and personalized academic intelligence around a persistent `Course -> Unit -> Topic` curriculum hierarchy.

---

## Key Capabilities

- **Syllabus-Anchored Curriculum:** Import, edit, reorder, and confirm `Course -> Unit -> Topic` syllabi.
- **Study Materials & Grounded Generation:** Upload course PDFs, PPTX slides, and DOCX notes with page/slide/section locators, SQLite FTS5 BM25 retrieval, and grounding modes (`syllabus_only`, `selected_sources`, `syllabus_plus_selected_sources`) with clickable citations across **Learn**, **Notes**, **Visual Revision**, and **Practice**.
- **Interactive Academic Assistant:** Course-, unit-, topic-, and page-scoped tutor with bounded conversation history, verified learning-profile context, and selective multimodal PDF visual analysis (`Pillow` + `pypdfium2`).
- **Practice Examinations & Mistake Recovery:** Configurable timed mock tests with rubric integrity, automatic **Mistake Bank** & **Weak Areas** diagnostics, spaced-revision tracking, and one-click **Targeted Practice Focus** (`Weak Topics`, `Mistake Topics`, `Unassessed Topics`, `Due for Revision`).
- **Exam Resources (PYQs):** Past-paper question extraction, topic mapping, and suggested answers.
- **Academic Reading Experience:** Figtree UI typography, Source Serif 4 academic typography, KaTeX math rendering, academic text-size controls (`16px`–`22px`), and Parchment, Midnight, Forest, Sepia, and Lavender themes.

## Technology Stack

- **Frontend:** React 19, Vite, TypeScript, Tailwind CSS, TanStack Query, Zustand, KaTeX, Lucide Icons
- **Backend:** FastAPI, SQLModel, SQLite (with FTS5), Alembic (`0001`–`0015`), Pydantic v2, `pypdf`, `python-docx`, `Pillow`, `pypdfium2`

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

# Verify running version & profile:
# http://127.0.0.1:8000/api/health
# Open UI:
# http://localhost:5173

# Hot-safe SQLite backup & clean shutdown:
.\scripts\backup_study_db.ps1
.\scripts\stop_local_v1.ps1
```

## Free-Only AI Configuration

Acadex enforces zero-cost cloud AI operation (`AI_FREE_ONLY=true`, `AI_MAX_RETRIES=0`, `MAX_CONCURRENT_OPS_PER_STUDENT=1`):
- `safe_mock`: Deterministic local mock provider for offline testing and UI verification (zero external calls).
- `restricted_multi_provider_live`: Free-tier `gemini-3.5-flash-lite` primary, domain-scoped `groq` (`algorithms`, `mathematics`, `computer_science`), and async-only `openrouter` free tier.

## Local Storage, Privacy & Backups

- All student profiles, syllabi, notes, conversations, and assessments are stored locally in `backend/study.db`, and uploaded files are stored locally under `uploads/` (with path-traversal protection).
- Personal databases, `.env` credentials, uploaded course materials, and local backups (`backups/`) are excluded from Git.
- Run `.\scripts\backup_study_db.ps1` anytime (even while the server is running) for a hot-safe SQLite snapshot.

## Known Limitations & Readiness

- Designed for local personal academic use; not hardened or certified for public multi-tenant hosting.
- Live AI generation depends on free-tier provider availability (e.g., transient Gemini `503` demand spikes).
- Source-grounded Notes, Learn, Assistant, and multimodal PDF image extraction have been live-verified; source-grounded Visual Revision and Practice are verified by offline regression tests.

## Documentation

- [docs/FEATURES.md](docs/FEATURES.md) — Verified capabilities and known limitations
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Frontend/backend stack and unit-first workflow
- [docs/AI_INFRASTRUCTURE.md](docs/AI_INFRASTRUCTURE.md) — Free-only AI policy, operating modes, and quota safeguards
- [docs/SETUP.md](docs/SETUP.md) — Prerequisites, installation, and local operating profiles
- [docs/DATABASE.md](docs/DATABASE.md) — SQLite path resolution and Alembic migrations (`0001`–`0015`)
- [docs/TESTING.md](docs/TESTING.md) — Offline backend (`pytest`) and frontend (`oxlint`, `tsc`, `vite build`) checks
- [docs/BACKUP_AND_RECOVERY.md](docs/BACKUP_AND_RECOVERY.md) — Online SQLite backup and restore procedure
- [docs/ROADMAP.md](docs/ROADMAP.md) — Completed phases and future work
- [PROJECT_STATUS.md](PROJECT_STATUS.md) · [CHANGELOG.md](CHANGELOG.md) · [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md)
