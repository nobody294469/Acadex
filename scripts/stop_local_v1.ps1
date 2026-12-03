$ErrorActionPreference = "Stop"
$RepoRoot = "d:\Study"
$PidFile = Join-Path $RepoRoot ".run_pids.json"

if (-not (Test-Path $PidFile)) {
    Write-Host "No active .run_pids.json found. Nothing to stop."
    exit 0
}

$data = Get-Content -Path $PidFile -Raw | ConvertFrom-Json

foreach ($procId in @($data.frontend_pid, $data.backend_pid)) {
    if ($procId) {
        try {
            & taskkill /PID $procId /T /F 2>$null | Out-Null
        } catch {}
    }
}

Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
Write-Host "ExamPrepAI local processes stopped cleanly."
