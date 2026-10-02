#!/usr/bin/env bash
# Runs the API (:8000) and the SPA (:5173) together; Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
if [ -x .venv/bin/python ]; then PY="$ROOT/.venv/bin/python"; else PY="$ROOT/.venv/Scripts/python.exe"; fi

(cd backend && "$PY" -m uvicorn app.main:app --reload --port 8000) &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT
echo "API:  http://localhost:8000/docs"
echo "App:  http://localhost:5173"
cd frontend && npm run dev
