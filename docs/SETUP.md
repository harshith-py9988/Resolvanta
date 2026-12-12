# Local Setup Guide — Resolvanta

This guide explains how to configure, run, and test **Resolvanta** on a clean checkout.

## Prerequisites
- **Python 3.11+**
- **Node.js 20+ (LTS)** and `npm`
- **MariaDB / MySQL** (running on `127.0.0.1:3306`) — *optional if you only want to run the automated SQLite test suite*

## 1. Configure Environment Variables
Copy `backend/.env.example` to `backend/.env` and set a strong `SECRET_KEY` and local database credentials:
```powershell
Copy-Item backend\.env.example backend\.env
```
By default:
- `AI_EXTERNAL_ENABLED=false` (Resolve AI runs locally using the Knowledge Base).
- `PRIVATE_LAB_PUBLIC_ENABLED=false` (keeps private practice routes disabled).
- `TURNSTILE_ENABLED=true` (uses Cloudflare's official localhost test keys when `APP_ENV=development` and keys are blank; set real keys before running in production).

## 2. Install Backend Dependencies & Run Migrations
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
```

## 3. Start Backend & Frontend Locally
In terminal 1 (Backend on `127.0.0.1:8000`):
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```
In terminal 2 (Frontend on `127.0.0.1:5173`):
```powershell
cd frontend
npm install
npm run build
npm run start
```
Open `http://localhost:5173` in your browser. (Use `npm run dev` during active development.)

## 4. Reproducible Automated Tests & Checks
All backend tests run cleanly on an isolated SQLite database without needing external API keys or private lab files:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v tests/test_resolvanta.py
```
Frontend lint and production build:
```powershell
cd frontend
npm run lint
npm run build
```

## 5. Render Deployment Notes
- A Blueprint configuration is provided in `render.yaml` (`resolvanta-backend` + `resolvanta-frontend`), and `requirements.txt` exists at both repo root and `backend/requirements.txt`.
- Set `BACKEND_INTERNAL_URL` on `resolvanta-frontend` to the internal or public URL of `resolvanta-backend`.
- Set `DB_SSL_ENABLED=true` on `resolvanta-backend` when connecting to TiDB Cloud over TLS.
- To enable Resolve AI in production, set `AI_EXTERNAL_ENABLED=true`, `AI_PROVIDER=openrouter`, `AI_SECONDARY_PROVIDER=gemini`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, and `GEMINI_UNBILLED_PROJECT_CONFIRMED=true` in Render Environment Variables (only free-tier models are allowed; Local KB fallback stays automatic).
