#!/bin/sh
set -e

echo "[college] creating tables"
python -m campus.cli init-db

if [ "${SEED_ON_START:-false}" = "true" ]; then
  echo "[college] loading the demo semester (skipped automatically if data exists)"
  python -m campus.cli seed || true
fi

echo "[college] starting portals + integration API on :8100"
exec uvicorn campus.main:app --host 0.0.0.0 --port 8100 --proxy-headers --forwarded-allow-ips="*"
