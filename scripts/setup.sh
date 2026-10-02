#!/usr/bin/env bash
# One-time local setup (macOS / Linux / Git Bash).
#   ./scripts/setup.sh           install, train (if needed), create + seed the SQLite database
#   ./scripts/setup.sh --reset   also wipe and reseed the database
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"

if [ ! -d .venv ]; then
  echo "[kairos] creating virtual environment"
  python3 -m venv .venv 2>/dev/null || python -m venv .venv
fi
if [ -x .venv/bin/python ]; then PY="$ROOT/.venv/bin/python"; else PY="$ROOT/.venv/Scripts/python.exe"; fi
"$PY" -m pip install --upgrade pip --quiet

echo "[kairos] installing backend + ML dependencies"
(cd backend && "$PY" -m pip install -r requirements-dev.txt --quiet)
if [ ! -f backend/.env ]; then
  cp backend/.env.example backend/.env
  SECRET="$("$PY" -c 'import secrets; print(secrets.token_urlsafe(48))')"
  sed -i.bak "s|^JWT_SECRET=.*|JWT_SECRET=${SECRET}|" backend/.env && rm -f backend/.env.bak
  echo "[kairos] created backend/.env with a random JWT_SECRET"
fi

if ! ls ml/models/*/model.joblib >/dev/null 2>&1; then
  echo "[kairos] training the model (about a minute)"
  (cd ml && "$PY" -m kairos_ml.training.train --version kairos-v1.0.0)
fi

if [ "${1:-}" = "--reset" ]; then rm -f backend/kairos.db backend/kairos.db-wal backend/kairos.db-shm; fi
echo "[kairos] migrating and seeding the database"
(cd backend && "$PY" -m app.cli init-db && "$PY" -m app.cli seed || true)

echo "[kairos] installing frontend dependencies"
(cd frontend && npm install --no-fund --no-audit)

echo
echo "[kairos] done. Start everything with ./scripts/dev.sh"
