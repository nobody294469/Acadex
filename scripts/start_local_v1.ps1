param(
    [ValidateSet("", "safe_mock", "restricted_dev_live", "restricted_multi_provider_live")]
    [string]$Profile = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = "d:\Study"
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$DbPath = Join-Path $BackendDir "study.db"
$PidFile = Join-Path $RepoRoot ".run_pids.json"
$EnvFile = Join-Path $RepoRoot ".env"

if (-not $Profile) {
    $envAiMode = "mock"
    $envOpProfile = "safe_mock"
    if (Test-Path $EnvFile) {
        foreach ($line in (Get-Content $EnvFile)) {
            if ($line -match '^\s*AI_MODE\s*=\s*(.+?)\s*$') { $envAiMode = $matches[1].Trim() }
            if ($line -match '^\s*AI_OPERATING_PROFILE\s*=\s*(.+?)\s*$') { $envOpProfile = $matches[1].Trim() }
        }
    }
    if ($envAiMode -ne "mock") {
        throw "Refusing to silently override .env (AI_MODE=$envAiMode, AI_OPERATING_PROFILE=$envOpProfile) with safe_mock. Pass -Profile explicitly: safe_mock, restricted_dev_live, or restricted_multi_provider_live."
    }
    $Profile = "safe_mock"
}

if (-not (Test-Path $VenvPython)) {
    throw "Backend virtual environment not found at $VenvPython"
}
if (-not (Test-Path $DbPath)) {
    throw "Expected SQLite database not found at $DbPath"
}
if (Test-Path $PidFile) {
    throw "Existing PID file found at $PidFile. Run scripts\stop_local_v1.ps1 first."
}

# Check port conflicts on localhost 8000 and 5173
foreach ($port in @(8000, 5173)) {
    $inUse = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($inUse) {
        throw "Port $port is already in use. Stop the existing process before starting ExamPrepAI."
    }
}

$env:AI_FREE_ONLY = "true"
$env:CLOUDFLARE_ENABLED = "False"

if ($Profile -eq "restricted_multi_provider_live") {
    $env:AI_MODE = "restricted_dev_live"
    $env:AI_AUTHORIZATION_TIER = "restricted_dev"
    $env:AI_OPERATING_PROFILE = "restricted_multi_provider_live"
    $env:GEMINI_ENABLED = "True"
    $env:GROQ_ENABLED = "True"
    $env:OPENROUTER_ENABLED = "True"
    $env:AI_MAX_RETRIES = "0"
    $env:AI_RESTRICTED_LEARN_NOTES_ONLY = "false"
    $env:HOURLY_GENERATION_LIMIT_PER_STUDENT = "30"
    $env:DAILY_GENERATION_LIMIT_PER_STUDENT = "100"
    $env:DAILY_TOKEN_LIMIT_PER_STUDENT = "250000"
    $env:MAX_CONCURRENT_OPS_PER_STUDENT = "1"
} elseif ($Profile -eq "restricted_dev_live") {
    $env:AI_MODE = "restricted_dev_live"
    $env:AI_AUTHORIZATION_TIER = "restricted_dev"
    $env:AI_OPERATING_PROFILE = "restricted_dev_live"
    $env:GEMINI_ENABLED = "True"
    $env:GROQ_ENABLED = "False"
    $env:OPENROUTER_ENABLED = "False"
    $env:AI_MAX_RETRIES = "0"
    $env:AI_RESTRICTED_LEARN_NOTES_ONLY = "false"
    $env:HOURLY_GENERATION_LIMIT_PER_STUDENT = "12"
    $env:DAILY_GENERATION_LIMIT_PER_STUDENT = "35"
    $env:DAILY_TOKEN_LIMIT_PER_STUDENT = "80000"
    $env:MAX_CONCURRENT_OPS_PER_STUDENT = "1"
} else {
    $env:AI_MODE = "mock"
    $env:AI_AUTHORIZATION_TIER = "mock"
    $env:AI_OPERATING_PROFILE = "safe_mock"
    $env:GROQ_ENABLED = "False"
    $env:OPENROUTER_ENABLED = "False"
}

$backendLog = Join-Path $RepoRoot "backend_v1.log"
$frontendLog = Join-Path $RepoRoot "frontend_v1.log"

$backendProc = Start-Process -FilePath $VenvPython `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--workers", "1" `
    -WorkingDirectory $BackendDir `
    -RedirectStandardOutput $backendLog `
    -RedirectStandardError (Join-Path $RepoRoot "backend_v1.err.log") `
    -PassThru -WindowStyle Hidden

$frontendProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173" `
    -WorkingDirectory $FrontendDir `
    -RedirectStandardOutput $frontendLog `
    -RedirectStandardError (Join-Path $RepoRoot "frontend_v1.err.log") `
    -PassThru -WindowStyle Hidden

@{
    profile = $Profile
    ai_mode = $env:AI_MODE
    backend_pid = $backendProc.Id
    frontend_pid = $frontendProc.Id
    started_at = (Get-Date).ToString("o")
} | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

# Wait up to 20s for health and frontend
$healthy = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Seconds 1
    try {
        $h = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 2
        if ($h.status -eq "healthy") {
            $healthy = $true
            break
        }
    } catch {}
}

if (-not $healthy) {
    Write-Warning "Backend health check did not respond within 20s. Check $backendLog"
}

Write-Host "ExamPrepAI v1.0.0-rc.1 started (Profile: $Profile | AI_MODE=$($env:AI_MODE))"
try {
    $aiStat = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/system/ai-status" -TimeoutSec 3
    Write-Host "Active AI Status: mode=$($aiStat.mode) | profile=$($aiStat.operating_profile) | providers=$($aiStat.enabled_providers -join ',')"
} catch {}
Write-Host "Application URL: http://localhost:5173"
Write-Host "Backend API:     http://127.0.0.1:8000/api/health"
Write-Host "To stop cleanly: .\scripts\stop_local_v1.ps1"
