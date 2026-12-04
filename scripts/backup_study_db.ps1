$ErrorActionPreference = "Stop"
$RepoRoot = "d:\Study"
$VenvPython = Join-Path $RepoRoot "backend\.venv\Scripts\python.exe"
$DbPath = Join-Path $RepoRoot "backend\study.db"
$BackupDir = Join-Path $RepoRoot "backups"

if (-not (Test-Path $DbPath)) {
    throw "Database not found at $DbPath"
}
if (-not (Test-Path $BackupDir)) {
    New-Item -ItemType Directory -Path $BackupDir | Out-Null
}

$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$dest = Join-Path $BackupDir "study_backup_$stamp.db"

& $VenvPython -c "import sqlite3; src=sqlite3.connect(r'$DbPath'); dst=sqlite3.connect(r'$dest'); src.backup(dst); dst.close(); src.close()"
Write-Host "Hot-safe SQLite backup created at $dest"
