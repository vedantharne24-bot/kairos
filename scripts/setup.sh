#!/usr/bin/env bash
# One-time local setup (macOS / Linux / Git Bash).
#   ./scripts/setup.sh           install, train (if needed), create + seed both databases
#   ./scripts/setup.sh --reset   also wipe and reseed the college ERP and Kairos databases
#
# Two apps are set up: the demo college ERP (college/, port 8100 — Student Information System +
# Assignment Portal) and Kairos (backend/ + frontend/). Kairos imports its demo data from the college.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
RESET="${1:-}"

if [ ! -d .venv ]; then
  echo "[kairos] creating virtual environment"
  python3 -m venv .venv 2>/dev/null || python -m venv .venv
fi
if [ -x .venv/bin/python ]; then PY="$ROOT/.venv/bin/python"; else PY="$ROOT/.venv/Scripts/python.exe"; fi
"$PY" -m pip install --upgrade pip --quiet
secret() { "$PY" -c 'import secrets; print(secrets.token_urlsafe(48))'; }

echo "[kairos] installing backend + ML dependencies"
(cd backend && "$PY" -m pip install -r requirements-dev.txt --quiet)
if [ ! -f backend/.env ]; then
  cp backend/.env.example backend/.env
  sed -i.bak "s|^JWT_SECRET=.*|JWT_SECRET=$(secret)|" backend/.env && rm -f backend/.env.bak
  echo "[kairos] created backend/.env with a random JWT_SECRET"
fi

echo "[college] installing the college ERP"
(cd college && "$PY" -m pip install -r requirements.txt --quiet)
if [ ! -f college/.env ]; then
  cp college/.env.example college/.env
  sed -i.bak "s|^CAMPUS_SECRET_KEY=.*|CAMPUS_SECRET_KEY=$(secret)|" college/.env && rm -f college/.env.bak
  echo "[college] created college/.env with a random CAMPUS_SECRET_KEY"
fi
echo "[college] loading the demo semester (skipped if it already exists)"
if [ "$RESET" = "--reset" ]; then (cd college && "$PY" -m campus.cli seed --reset); else (cd college && "$PY" -m campus.cli seed || true); fi

if ! ls ml/models/*/model.joblib >/dev/null 2>&1; then
  echo "[kairos] training the model (about a minute)"
  (cd ml && "$PY" -m kairos_ml.training.train --version kairos-v1.0.0)
fi

if [ "$RESET" = "--reset" ]; then rm -f backend/kairos.db backend/kairos.db-wal backend/kairos.db-shm; fi
echo "[kairos] migrating the database"
(cd backend && "$PY" -m app.cli init-db)

# Kairos's demo seed imports everything from the college's API, so the college must be running for it.
echo "[kairos] starting the college ERP briefly to import the demo data"
(cd college && "$PY" -m uvicorn campus.main:app --port 8100 >/dev/null 2>&1) &
COLLEGE_PID=$!
trap 'kill $COLLEGE_PID 2>/dev/null || true' EXIT
for _ in $(seq 1 60); do
  if "$PY" -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8100/health', timeout=2)" 2>/dev/null; then break; fi
  sleep 1
done
echo "[kairos] seeding demo data from the college (skipped if users exist; ~2 minutes)"
(cd backend && "$PY" -m app.cli seed || true)
kill $COLLEGE_PID 2>/dev/null || true

echo "[kairos] installing frontend dependencies"
(cd frontend && npm install --no-fund --no-audit)

echo
echo "[kairos] done. Start everything with ./scripts/dev.sh"
