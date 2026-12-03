# Backup & Recovery

**Default Local Database:** `backend/study.db` (`alembic_version = 0012_unified_exam_resources`).

## 1. Safe Online Backup
Use Python's `sqlite3.Connection.backup()` API rather than copying raw `.db` files while the server is writing:
```python
import sqlite3
from pathlib import Path

src = Path("backend/study.db")
dst = Path("backups/study_backup_YYYYMMDD_HHMMSS.db")
dst.parent.mkdir(parents=True, exist_ok=True)

with sqlite3.connect(src) as s_conn, sqlite3.connect(dst) as d_conn:
    s_conn.backup(d_conn)
```
Also back up `uploads/` (uploaded source documents and generated exports).

## 2. Integrity Verification
```python
import sqlite3
with sqlite3.connect("backups/study_backup_YYYYMMDD_HHMMSS.db") as conn:
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    print("Alembic:", conn.execute("SELECT version_num FROM alembic_version").fetchone())
```

## 3. Restore Procedure
1. Stop the backend (`uvicorn`) process cleanly (`.\scripts\stop_local_v1.ps1`).
2. Copy the current `backend/study.db` to a `.pre_restore` backup.
3. Restore the verified backup into `backend/study.db` via `sqlite3.Connection.backup()`.
4. Run `alembic current` and `PRAGMA integrity_check`.
5. Restart the backend and verify `GET /api/health` and `GET /api/system/ai-status`.
