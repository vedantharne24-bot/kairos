# Deployment

## 1. Local development (no Docker)

```bash
./scripts/setup.sh            # or ./scripts/setup.ps1 on Windows: venv, deps, model, college + Kairos DBs, seeds, npm install
./scripts/dev.sh              # or ./scripts/dev.ps1: college ERP on :8100 + API on :8000 + SPA on :5173
```

Uses SQLite (`backend/kairos.db`, `college/campus.db`). Point `DATABASE_URL` at a MySQL server to develop Kairos against MySQL
instead. Leave `COLLEGE_API_URL` empty in `backend/.env` to run Kairos stand-alone (manual entry).

## 2. Docker Compose (MySQL 8.4 + API + nginx + college ERP)

```bash
cp .env.example .env          # set MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD, JWT_SECRET
docker compose up --build
```

| Service | Port | Notes |
|---|---|---|
| `mysql` | internal | utf8mb4, health-checked, data in the `mysql-data` volume |
| `backend` | 8000 | On start: `alembic upgrade head` → trains a model if none is baked in → optional demo seed (`SEED_ON_START=true`) → Uvicorn with 2 workers |
| `frontend` | 8080 | Static SPA served by nginx; `/api/*` and `/health` proxied to the backend (same origin, so no CORS needed) |
| `college` | 8100 | Demo college ERP (SIS + Assignment Portal) with its own SQLite database in the `college-data` volume. Seeds a demo semester when `SEED_ON_START=true`, then serves the portals and the integration API. Sends signed webhooks to `backend` |

The backend waits for `college` to be healthy, so with `SEED_ON_START=true` Kairos's seed imports its demo students from the
already-seeded college. Set `CAMPUS_SECRET_KEY`, `COLLEGE_API_KEY` and `COLLEGE_WEBHOOK_SECRET` in `.env`.

Open http://localhost:8080. Set `SEED_ON_START=false` for a clean database.

## 3. Production checklist

| Area | Action |
|---|---|
| Secrets | `ENVIRONMENT=production` (the API refuses to start without `JWT_SECRET`); generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`; keep secrets in a secret manager, never in images |
| HTTPS | Terminate TLS at the load balancer or nginx; set `COOKIE_SECURE=true` so refresh cookies are HTTPS-only |
| Database | Managed MySQL 8 with automated backups and point-in-time recovery; run `python -m app.cli init-db` (Alembic) as a release step |
| Demo data | Never run `seed` in production (`seed --reset` is refused when `ENVIRONMENT=production`) |
| Faculty access | Set a strong `FACULTY_INVITE_CODE` (or leave it empty and provision accounts administratively); grant each faculty member class or subject access in **Admin → Classes & access**, and set exam dates there each semester |
| Scaling | API is stateless: scale workers/instances horizontally. Move rate limiting to Redis when running more than one instance |
| Scheduled jobs | Nightly `python -m app.cli recalculate-all` (keeps predictions current as exams approach) and weekly `python -m app.cli weekly-reports` via cron, Kubernetes CronJob or Cloud Scheduler |
| Notifications | Configure `SMTP_*` for email; integrate a WhatsApp Business provider in `notification_service.deliver_pending` |
| Models | Bake trained artifacts into the image or mount `MODEL_DIR` from object storage; activate new versions in Admin → Models |
| Observability | Logs go to stdout with a request ID (`X-Request-ID`) on every response; ship them to your log platform; `/health` is liveness (model status), `/ready` is readiness (503 until the model warm-up finishes) |
| College ERP | Point `COLLEGE_API_URL` at the institution's integration API (or an adapter) and set a strong `COLLEGE_API_KEY` and `COLLEGE_WEBHOOK_SECRET`; expose `/api/v1/integrations/college/webhook` to the college only (it is HMAC-verified either way); keep `COLLEGE_SYNC_INTERVAL_SECONDS` > 0 as a safety net. Linked records are read-only in Kairos, so corrections happen in the college system |
| Privacy | Restrict DB access; audit `access_logs`; define a retention policy for academic records; obtain institutional approval and student consent before using real data |

## 4. Continuous integration

[`.github/workflows/ci.yml`](../.github/workflows/ci.yml) runs on every push and pull request:

| Job | What it proves |
|---|---|
| ML | data generation, cleaning, validation, leakage guards, model loading and behaviour |
| College ERP | live check-in and auto-absent, marks grid and CSV import, quizzes and grading, identity verification, change feed, CSRF, role separation, demo seed |
| Backend (SQLite) | lint, 44 API/service tests (including link-and-sync end-to-end against the real college app), `alembic check` (migrations match the models) |
| Backend (MySQL 8.4) | migrations, the demo seed and the full backend suite on a real MySQL service |
| Frontend | type checking, unit/component tests, production build |
| End-to-end | Playwright journeys in Chromium against a freshly seeded backend and the Vite-served app |

## 5. Cloud mapping

| Component | AWS | Google Cloud | Azure |
|---|---|---|---|
| SPA | S3 + CloudFront | Cloud Storage + Cloud CDN | Static Web Apps |
| API container | ECS Fargate / App Runner | Cloud Run | Container Apps |
| MySQL | RDS for MySQL / Aurora | Cloud SQL for MySQL | Azure Database for MySQL |
| Secrets | Secrets Manager | Secret Manager | Key Vault |
| Scheduled jobs | EventBridge Scheduler → ECS task | Cloud Scheduler → Cloud Run job | Container Apps jobs |
| Model artifacts | S3 | Cloud Storage | Blob Storage |
| Email | SES (SMTP) | SendGrid / SMTP relay | Communication Services |

A minimal cloud deployment is: the frontend image (or `dist/` on a CDN) + the backend container + a managed MySQL instance,
with the CDN routing `/api/*` to the backend so cookies stay first-party.

## 6. Upgrading the model

1. Train: `python -m kairos_ml.training.train --data <export.csv> --version kairos-v<date>` (writes `ml/models/<version>/`).
2. Review `evaluation_report.md` (metrics vs the previous version, calibration, coverage, per-category errors).
3. Deploy the artifact (image rebuild or `MODEL_DIR` sync) → it appears in **Admin → Models** → **Activate**.
4. Optional: `python -m app.cli recalculate-all` to refresh every student's prediction with the new version.
