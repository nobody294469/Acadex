# Testing & Verification

All automated tests run **100% offline** in `mock` or deterministic stub mode with zero external AI inference.

## 1. Backend Test Suite (`344 passed`)
```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests -q
```
Includes regression coverage for:
- Syllabus extraction & curriculum hierarchy
- Unit-first `StudyGuideService` batching, progressive persistence, pause/resume, and provenance
- `QuestionGeneratorService` blueprint invariants, `(unit_id, is_numerical)` batching, `SemanticQuestionValidator.validate_batch`, and cumulative `op_ctx` rehydration
- `EvaluationService` deterministic MCQ/numerical grading and bounded subjective evaluation
- `PYQService` extraction, mapping, and bulk suggested answers
- `AIExecutionController` & `AIQuotaManager` dispatch-based accounting, concurrency slot isolation, and startup recovery
- `backend/tests/test_phase_7_2c_benchmark.py` (uses synthetic `backend/evaluations/datasets/academic_corpus_v1.json`)

## 2. Frontend Checks
```powershell
cd frontend
npm run lint        # oxlint (0 warnings, 0 errors)
npx tsc --noEmit    # TypeScript typecheck
npm run build       # Vite production bundle
```

## 3. Fresh Database Migration Check
```powershell
cd backend
$env:DATABASE_URL="sqlite:///./fresh_test.db"
.\.venv\Scripts\python.exe -m alembic upgrade head
```
