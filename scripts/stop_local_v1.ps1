$ErrorActionPreference = "Stop"
$RepoRoot = "d:\Study"
$PidFile = Join-Path $RepoRoot ".run_pids.json"

if (Test-Path $PidFile) {
    $data = Get-Content -Path $PidFile -Raw | ConvertFrom-Json
    foreach ($procId in @($data.frontend_pid, $data.backend_pid)) {
        if ($procId) {
            try {
                & taskkill /PID $procId /T /F 2>$null | Out-Null
            } catch {}
        }
    }
    Remove-Item -Path $PidFile -Force -ErrorAction SilentlyContinue
}

# Also clean up any stale listeners on ports 8000 or 5173 to prevent version mismatch
foreach ($port in @(8000, 5173)) {
    $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($conn in $listeners) {
        if ($conn.OwningProcess -and $conn.OwningProcess -ne 0) {
            try {
                & taskkill /PID $conn.OwningProcess /T /F 2>$null | Out-Null
            } catch {}
        }
    }
}

Write-Host "ExamPrepAI local processes stopped cleanly."
