#!/bin/sh
set -e

echo "[kairos] applying database migrations"
python -m app.cli init-db

if ! ls /srv/ml/models/*/model.joblib >/dev/null 2>&1; then
  echo "[kairos] no trained model found — running the training pipeline"
  (cd /srv/ml && python -m kairos_ml.training.train)
fi

if [ "${SEED_ON_START:-false}" = "true" ]; then
  echo "[kairos] seeding demo data (skipped automatically if users already exist)"
  python -m app.cli seed || true
fi

echo "[kairos] starting API"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${WEB_CONCURRENCY:-2}" --proxy-headers --forwarded-allow-ips="*"
