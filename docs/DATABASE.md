# Database & Migrations

## 1. Engine & Path Resolution
- **Default Database:** SQLite anchored absolutely to `backend/study.db` via `resolve_database_url()` in `backend/app/core/config.py`.
- **PostgreSQL Compatibility:** `DATABASE_URL` supports PostgreSQL URLs, though V1 local testing uses SQLite.

## 2. Initializing a Fresh Database
New developers do **not** need an existing `study.db`. Run Alembic migrations from `backend/`:
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
```

## 3. Migration History (`backend/alembic/versions/`)
- `0001_baseline`: Core student, subject, unit, topic, learning, notes, tests, attempts, evaluation, mistakes, and revision tables.
- `0002_add_test_generation_fields`: `generation_status` and `generation_error` on `tests`.
- `0003_make_question_correct_answer_nullable`: Nullable `correct_answer` for subjective questions.
- `0004_add_test_archived`: `is_archived` on `tests`.
- `0005_add_ai_usage_and_provenance`: `ai_operations`, `ai_provider_calls`, `ai_quota_reservations`, and provenance columns.
- `0006_add_activity_and_topic_progress`: `student_activities` and `topic_progress`.
- `0007_add_visual_revisions`: `visual_revisions`.
- `0008_add_pyq_tables`: `pyq_papers`, `pyq_choice_groups`, `pyq_questions`, `pyq_topic_mappings`, `pyq_review_records`.
- `0009_curriculum_meta`: `course_code`, `supplementary_json`, and topic `description`.
- `0010_study_guides_and_jobs`: `study_guides`, `study_guide_sections`, `generation_jobs`, `study_guide_messages`.
- `0011_visual_and_test_customization`: Customization columns on `visual_revisions` and `tests`.
- `0012_unified_exam_resources`: Unified resource fields on `pyq_papers` and `pyq_questions`.
