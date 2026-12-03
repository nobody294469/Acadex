# Setup & Local Operating Profiles

## 1. Prerequisites
- Python 3.11+ (tested on Python 3.13)
- Node.js 18+ (tested on Node 24) and `npm`

## 2. Environment Configuration
1. Copy `.env.example` to `.env` in the repository root:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Keep `AI_MODE=mock` for offline development, or set `GEMINI_API_KEY` for controlled local live testing. Never commit `.env`.

## 3. Backend & Frontend Installation
```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head

# Frontend
cd ..\frontend
npm install
```

## 4. Local Operating Profiles (Windows)
- **Safe Mock Mode (Default):**
  ```powershell
  .\scripts\start_local_v1.ps1 -Profile safe_mock
  ```
  Runs `AI_MODE=mock` on `127.0.0.1:8000` and Vite on `127.0.0.1:5173` with zero external AI calls.
- **Controlled Personal Live Mode:**
  ```powershell
  .\scripts\start_local_v1.ps1 -Profile restricted_dev_live
  ```
  Uses `gemini-3.5-flash-lite` with `AI_FREE_ONLY=true`, `GROQ_ENABLED=False`, `OPENROUTER_ENABLED=False`, and local safety caps (`12/hr`, `35/day`, `80,000 tokens/day`, `1` concurrent, `AI_MAX_RETRIES=0`).
- **Shutdown:**
  ```powershell
  .\scripts\stop_local_v1.ps1
  ```
