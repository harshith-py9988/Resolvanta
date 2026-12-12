#!/bin/sh
set -eu

cd /app/backend
echo "[entrypoint] Running Alembic migrations..."
alembic upgrade head

echo "[entrypoint] Starting FastAPI backend on 127.0.0.1:8000..."
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers &
BACKEND_PID=$!

cleanup() {
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "[entrypoint] Waiting for FastAPI health check..."
READY=0
i=1
while [ "$i" -le 30 ]; do
  if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo "[entrypoint] FastAPI backend exited prematurely."
    exit 1
  fi
  if python -c "import urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2); exit(0 if r.status == 200 else 1)" 2>/dev/null; then
    READY=1
    break
  fi
  sleep 1
  i=$((i + 1))
done

if [ "$READY" -ne 1 ]; then
  echo "[entrypoint] FastAPI backend failed health check within 30s."
  exit 1
fi

FRONTEND_PORT="${PORT:-10000}"
echo "[entrypoint] Starting Next.js frontend on 0.0.0.0:${FRONTEND_PORT}..."
cd /app/frontend
exec node node_modules/next/dist/bin/next start -H 0.0.0.0 -p "$FRONTEND_PORT"
