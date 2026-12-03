#!/usr/bin/env bash
# Runs the college ERP (:8100), the Kairos API (:8000) and the Kairos app (:5173) together; Ctrl+C stops all.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
if [ -x .venv/bin/python ]; then PY="$ROOT/.venv/bin/python"; else PY="$ROOT/.venv/Scripts/python.exe"; fi

(cd college && "$PY" -m uvicorn campus.main:app --reload --port 8100) &
COLLEGE_PID=$!
(cd backend && "$PY" -m uvicorn app.main:app --reload --port 8000) &
API_PID=$!
trap 'kill $COLLEGE_PID $API_PID 2>/dev/null || true' EXIT
echo "Kairos app:      http://localhost:5173"
echo "Kairos API docs: http://localhost:8000/docs"
echo "College portals: http://localhost:8100   (Student Information System + Assignment Portal)"
cd frontend && npm run dev
