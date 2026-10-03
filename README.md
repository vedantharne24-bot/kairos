# Kairos — AI-Based Student Exam Performance Predictor

> **Know where you stand before the exam.**
> Kairos turns a student's internal marks, attendance, assignments and study habits into an honest
> forecast of their end-semester result, explains exactly what is driving it, and tells them what to do
> next — while there is still time to act. Faculty get privacy-conscious class analytics.

*Kairos* (Greek: the opportune moment to act) answers the persona's own words:
“I wish someone could tell me how I'm likely to perform before the exam so I can improve in time.”

| | |
|---|---|
| **Stack** | React 19 · TypeScript · Tailwind v4 · Framer Motion · Recharts · Three.js / R3F — FastAPI · SQLAlchemy 2 · Alembic · MySQL 8 (SQLite for zero-setup dev) — scikit-learn · SHAP · pandas |
| **ML** | Gradient-boosting regressor (marks) + calibrated logistic classifier (pass/fail) blended into one honest pass probability, split-conformal "likely range", exact SHAP explanations |
| **Tests** | 14 ML · 39 backend (incl. full API journey) · 18 frontend unit · 4 Playwright end-to-end journeys in a real browser · CI runs the backend suite on SQLite **and MySQL 8.4** |
| **Data** | Clearly-labelled **synthetic** training data and **fictional** demo users — see [Limitations](#17-limitations) |

---

## Contents
1. [Project overview](#1-project-overview) · 2. [Problem statement](#2-problem-statement) · 3. [Features](#3-features) ·
4. [Architecture](#4-architecture) · 5. [Tech stack](#5-tech-stack) · 6. [Folder structure](#6-folder-structure) ·
7. [Installation](#7-installation) · 8. [Environment variables](#8-environment-variables) · 9. [Database setup](#9-database-setup) ·
10. [ML training](#10-ml-training) · 11. [Running the backend](#11-running-the-backend) · 12. [Running the frontend](#12-running-the-frontend) ·
13. [Demo accounts](#13-demo-accounts) · 14. [API documentation](#14-api-documentation) · 15. [Testing](#15-testing) ·
16. [Deployment](#16-deployment) · 17. [Limitations](#17-limitations) · 18. [Future scope](#18-future-scope)

**New here? Read the [User guide](docs/USER_GUIDE.md): every feature, step by step.**

Deeper documentation: [Architecture](docs/ARCHITECTURE.md) · [ML documentation](docs/ML_DOCUMENTATION.md) ·
[API documentation](docs/API_DOCUMENTATION.md) · [Deployment](docs/DEPLOYMENT.md) · [Design system](docs/DESIGN_SYSTEM.md) ·
[Dataset datasheet](ml/data/DATASHEET.md) · [Evaluation report](ml/models/kairos-v1.0.0/evaluation_report.md)

---

## 1. Project overview

Kairos is a full-stack academic-intelligence platform built around the persona **Priya Sharma**, a 20-year-old
third-year B.Tech Computer Engineering student in Pune who wants to know — before the final exam — whether her
preparation is enough, which subjects need attention, and what to do about it.

It implements the complete customer journey from the persona documents:

| Journey stage | What Kairos provides |
|---|---|
| **Awareness** | Landing page with a 3D "prediction engine" visual and the persona's question |
| **Consideration** | *Live model playground* calling the real model (`POST /ml/demo-predict`), feature tour, privacy section, public **model card** with real test metrics |
| **Decision** | Registration (student, or faculty with an institution invite code), sign-in, referral links |
| **Onboarding** | 5-step guided setup: class & roll number → subjects → per-subject academic data → study preferences & privacy → review & generate |
| **Usage** | Dashboard, prediction insight (gauge, SHAP waterfall, what-if simulator), weak-subject analysis, recommendations, 7-day study plan, early warnings, weekly reports (+PDF) |
| **Loyalty / Advocacy** | Prediction history, achievement badges, plan follow-through, predicted-vs-actual exam tracking, referral invites |

## 2. Problem statement

Students only learn how prepared they were *after* the exam. Marks, attendance, assignments and study habits live in
different places, nobody combines them into a single forward-looking picture, generic advice ignores each student's
situation, and teachers cannot individually monitor every student. Kairos predicts end-semester performance per subject
from data available mid-semester, explains the prediction, and converts it into specific, prioritised actions — and gives
faculty an early, privacy-respecting view of who needs support.

## 3. Features

**Prediction & explainability**
- Expected marks per subject (0–100) and a credit-weighted overall score, with a **split-conformal likely range** (≈80% coverage on held-out students).
- **Pass probability**: calibrated classifier blended with the regressor's error distribution (weight chosen on validation data) so the score and the probability never contradict each other.
- **Risk engine** (low / medium / high) per subject and overall, with configurable thresholds.
- **Exact SHAP** explanations on the raw inputs, shown as a waterfall from "typical student" to "your prediction" plus plain-language sentences that describe associations, not causes.
- **What-if simulator**: move study hours / attendance / assignments / internal marks and the model re-scores instantly (nothing stored), including realistic limits such as "attending every remaining lecture reaches ~77%".
- **Reliability** indicator from data completeness; predictions are always presented as estimates.

**Weak subjects, recommendations, plans**
- Priority score combining fail risk, gap to the student's own target, exam proximity, controllable deficits and credits — with the *reasons* each subject is flagged.
- **Recommendation engine** with model-estimated impact (counterfactual re-scoring): study time, pending assignments, attendance, topic revision, past papers, mock tests, faculty help, time rebalancing. Unmodelled actions carry no invented numbers. Dismissed suggestions aren't repeated for a week.
- **Personalised 7-day study plan** from the student's weekly budget, study days and session length, targeting self-rated weak topics and exam dates. Tasks can be completed (auto-logs study time), rated, moved, resized, added or removed.

**Monitoring**
- **Automatic recalculation** when data changes *meaningfully* (configurable per-feature thresholds); rapid edits coalesce in history.
- **Early warnings**: prediction drops, risk increases, new high-risk subjects, low attendance, low assignment completion, study-activity drops, approaching exams — de-duplicated with cool-downs and escalation; delivered in-app and via email (SMTP) / WhatsApp provider outbox.
- **Weekly reports** generated automatically and on demand, viewable in-app, printable and downloadable as **PDF**.

**Faculty & administration**
- Class overview (KPIs, risk distribution, prediction and engagement trends — attendance, assignment completion, internal marks), subject analytics, anonymised attendance-vs-performance scatter, students-requiring-attention list with reasons and name/roll search, class report PDF, filters by class, subject, risk and period.
- **Privacy**: faculty see only assigned classes; individual drill-down requires student consent and is written to an audit log; contact details are never exposed.
- **Admin**: every decision threshold is editable with validation; **classes & access** (set exam dates and planned lectures per class, grant/revoke faculty access per class or per subject); model registry with activation.

**Experience**
- Distinctive "Ink & Signal" design system, dark/light themes (persisted), responsive layouts with a mobile tab bar, meaningful motion that respects `prefers-reduced-motion`, a lazy-loaded 3D hero with an SVG fallback, loading/empty/error states on every page, keyboard and screen-reader support.

## 4. Architecture

```mermaid
flowchart LR
  subgraph Browser
    SPA["React SPA<br/>(Vite, TS, Tailwind)"]
  end
  subgraph API["FastAPI backend"]
    R[REST routers + RBAC] --> S[Domain services]
    S --> FB[Feature builder]
    S --> RE[Risk & subject analysis]
    S --> REC[Recommendation engine]
    S --> PL[Study-plan generator]
    S --> AL[Alert engine]
    S --> REP[Reports + PDF]
    S --> FA[Faculty analytics]
    FB --> REG[Model registry]
  end
  subgraph ML["kairos_ml package"]
    TR[Training pipeline] --> ART[(Versioned artifact<br/>model.joblib + metadata)]
    B[Inference bundle<br/>predict · explain]
  end
  DB[(MySQL 8 / SQLite)]
  SPA -- "JSON /api/v1 (JWT + httpOnly refresh)" --> R
  S <--> DB
  REG --> B
  ART --> REG
```

Request flow for a data change: **student edits attendance → validated write → feature builder recomputes features →
meaningful-change check → model predicts + explains → risk/priority → recommendations → alerts (+ outbox) → achievements → UI toast "Prediction recalculated"**.
Details in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 5. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Frontend | React 19, TypeScript, Vite 8, Tailwind CSS v4 | Typed components, fast builds, token-driven theming |
| Data fetching | TanStack Query 5 | Caching, invalidation after mutations, retries |
| Motion & charts | Framer Motion, Recharts, custom SVG (gauge, waterfall) | Purposeful animation; charts that answer specific questions |
| 3D | three.js + @react-three/fiber | Hero "prediction engine", lazy-loaded, paused off-screen, SVG fallback |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Typed REST API with OpenAPI docs, migrations |
| Database | MySQL 8 (Docker/production), SQLite (local fallback) | Same models + migrations on both |
| Auth | bcrypt, PyJWT access tokens, rotating hashed refresh tokens in httpOnly cookies | Real authentication with reuse detection |
| ML | pandas, NumPy, scikit-learn, SHAP, joblib | Model selection, calibration, explanations, serialisation |
| Reports | ReportLab | Server-side PDFs |

## 6. Folder structure

```
CourseProject/
├── backend/                     FastAPI service
│   ├── app/
│   │   ├── api/routes/          auth, students, academic_data, predictions, recommendations,
│   │   │                        study_plans, alerts, reports, analytics, ml, admin, meta
│   │   ├── auth/                passwords (bcrypt), tokens (JWT + refresh rotation), RBAC dependencies
│   │   ├── core/                config, thresholds, errors, rate limiting, logging, time
│   │   ├── db/                  declarative base, session
│   │   ├── models/              32 normalised tables (identity, academic, prediction, planning, engagement)
│   │   ├── schemas/             Pydantic request/response models
│   │   ├── ml/                  model registry, DB → feature builder, narrative (plain-language SHAP)
│   │   ├── analytics/           risk & subject analysis, faculty analytics
│   │   ├── recommendations/     recommendation engine
│   │   ├── reports/             weekly reports, PDF rendering
│   │   ├── services/            prediction, plan, alert, notification, achievement, auth, student, academic
│   │   ├── seed/                demo-data simulator (replays a semester through the real model)
│   │   ├── cli.py               init-db, seed, scheduled jobs, schema/training-data export
│   │   └── main.py
│   ├── tests/                   pytest: auth, RBAC, full student journey, faculty, ML services
│   ├── alembic.ini · Dockerfile · requirements*.txt · .env.example
├── ml/                          kairos_ml package (installed into the backend environment)
│   ├── kairos_ml/
│   │   ├── datasets/            reproducible synthetic data generator
│   │   ├── preprocessing/       cleaning, validation, sklearn preprocessing
│   │   ├── training/            candidates + training orchestrator
│   │   ├── evaluation/          metrics + Markdown evaluation report
│   │   ├── inference/           serialisable bundle: predict, explain (SHAP)
│   │   └── features.py          the feature contract shared by training and serving
│   ├── data/                    raw/academic_synthetic_v1.csv, DATASHEET.md
│   ├── models/                  kairos-v1.0.0/{model.joblib, metadata.json, evaluation_report.md}
│   └── tests/
├── frontend/                    React SPA
│   ├── src/{pages, layouts, components, charts, three, hooks, context, services, styles, utils, test}
│   └── e2e/                     Playwright journeys against the real stack
├── database/
│   ├── migrations/              Alembic environment + versions
│   ├── seed/                    curriculum.json, names.json (fictional)
│   └── schema.mysql.sql         generated MySQL 8 DDL (reference)
├── docs/                        USER_GUIDE, ARCHITECTURE, ML_DOCUMENTATION, API_DOCUMENTATION, DEPLOYMENT, DESIGN_SYSTEM, openapi.json
├── scripts/                     setup + dev helpers (PowerShell and bash)
├── .github/workflows/ci.yml     ML, backend (SQLite + MySQL 8.4), frontend, end-to-end
├── docker-compose.yml · .env.example · LICENSE
```

## 7. Installation

**Prerequisites:** Python 3.11+ (3.12 tested), Node.js 20+ (24 tested). Optional: Docker for the MySQL stack.

One-command setup (creates `.venv`, installs everything, trains the model if needed, creates and seeds the database):

```powershell
./scripts/setup.ps1          # Windows PowerShell
```
```bash
./scripts/setup.sh           # macOS / Linux / Git Bash
```

Manual setup:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
cd backend
pip install -r requirements-dev.txt     # also installs ../ml in editable mode
cp .env.example .env                    # then set JWT_SECRET
cd ../frontend && npm install
```

## 8. Environment variables

Backend (`backend/.env`, see [`backend/.env.example`](backend/.env.example)):

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./kairos.db` | SQLAlchemy URL; MySQL: `mysql+pymysql://user:pass@host:3306/kairos?charset=utf8mb4` |
| `JWT_SECRET` | *(required in production)* | HMAC key for access tokens |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` | 30 / 7 | Session lifetimes |
| `COOKIE_SECURE` | false | Set `true` behind HTTPS |
| `CORS_ORIGINS` | localhost:5173 | Allowed browser origins (comma-separated) |
| `FACULTY_INVITE_CODE` | — | Required for faculty self-registration (empty disables it) |
| `MODEL_DIR` / `MODEL_VERSION` | `../ml/models` / newest | Where trained artifacts live; optional version pin |
| `SMTP_HOST` … `SMTP_FROM` | — | Email delivery for alerts (otherwise recorded as `logged`) |
| `SEED_DEMO_PASSWORD` | — | Password for demo accounts created by `seed` |
| `TIMEZONE` | Asia/Kolkata | Calendar dates (exams, plans, reports) |

Docker Compose uses the root [`.env.example`](.env.example). Decision thresholds (risk levels, alert rules,
recalculation sensitivity, report cadence) are **not** environment variables — administrators edit them in the app
(`/admin`), stored in `app_settings`, with defaults documented in [`backend/app/core/thresholds.py`](backend/app/core/thresholds.py).

## 9. Database setup

- **Local (zero setup):** SQLite file `backend/kairos.db`.
  ```bash
  cd backend
  python -m app.cli init-db          # Alembic upgrade to head
  python -m app.cli seed             # demo data (add --reset to wipe and reseed)
  ```
- **MySQL 8:** set `DATABASE_URL`, then run the same commands — or use Docker Compose, which does it automatically.
- Schema: 32 normalised tables with primary/foreign keys, cascades, unique constraints, CHECK constraints and indexes.
  Reference DDL: [`database/schema.mysql.sql`](database/schema.mysql.sql) (regenerate with `python -m app.cli export-schema`).
  ER overview in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#5-data-model).

## 10. ML training

```bash
cd ml
python -m kairos_ml.datasets.synthetic          # optional: regenerate the synthetic dataset (seeded)
python -m kairos_ml.training.train --version kairos-v1.0.0
python -m pytest tests
```

The pipeline cleans and validates the data, splits **by student** (70/15/15), compares candidate models with 5-fold
GroupKFold, tunes the winner, calibrates probabilities, fits the conformal interval, evaluates once on the held-out test
set, computes SHAP importances and writes `ml/models/<version>/` (bundle, metadata, Markdown report).
Held-out results of the shipped model (synthetic data):

| Expected marks | Value | | Pass / fail (fail = positive) | Value |
|---|---|---|---|---|
| MAE | **5.68** marks (baseline 11.57) | | ROC-AUC | **0.946** |
| RMSE | 7.13 | | Fail recall / precision | 0.716 / 0.697 |
| R² | 0.773 | | Accuracy / balanced | 0.930 / 0.837 |
| Within ±10 marks | 84.7% | | Brier (calibrated) | 0.049 |
| Likely-range coverage | 79.1% (target 80%, ±8.8) | | Log loss: ensemble vs classifier only | 0.1674 vs 0.1679 |

Train on institutional data: `python -m kairos_ml.training.train --data path/to/export.csv` (same columns as the
synthetic file; `python -m app.cli export-training-data` produces it from recorded predictions and actual results).
Full details: [docs/ML_DOCUMENTATION.md](docs/ML_DOCUMENTATION.md).

## 11. Running the backend

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```
OpenAPI docs: http://localhost:8000/docs · health: http://localhost:8000/health

## 12. Running the frontend

```bash
cd frontend
npm run dev            # http://localhost:5173 (proxies /api to :8000)
npm run build          # production build in dist/
```

## 13. Demo accounts

Created by `python -m app.cli seed` (development only). All share the password in `SEED_DEMO_PASSWORD`
(**`Kairos@2026`** in the example env files). All people and the institution are **fictional**.

| Role | Email | What you'll see |
|---|---|---|
| Student | `priya.sharma@student.example.com` | 10 weeks of history; Operating Systems slipping into high risk (attendance, pending assignments, declining tests, skipped study sessions) while other subjects improve |
| Faculty | `meera.deshpande@faculty.example.com` | Mentor of TE-COMP-A (36 students), OS teacher for TE-COMP-A/B |
| Faculty | `rahul.joshi@faculty.example.com` | Mentor of TE-COMP-B and SE-COMP-A |
| Admin | `admin@kairos.example.com` | Thresholds and model registry |

97 other fictional students (three classes) make the faculty analytics meaningful.
To experience **onboarding from scratch**, register a new student (choose class TE-COMP-A and any free roll number).
Faculty self-registration uses the invite code `FACULTY_INVITE_CODE` (`DIE-FACULTY-2026` in the example env); a new faculty account sees no student data until an admin grants class access in **Admin → Classes & access**.

**Suggested demo path:** landing → live model → register → onboarding → first-prediction reveal → *Why this prediction?* →
what-if → recommendations → study plan (tick a task) → weekly report PDF → sign in as Priya to see history and alerts →
change OS attendance to trigger an early warning → sign in as faculty → class overview, subjects, attention list → model card.

## 14. API documentation

Interactive OpenAPI at `/docs` (Swagger) and `/redoc`; the spec is exported to [`docs/openapi.json`](docs/openapi.json).
Endpoint guide with roles and examples: [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md).

## 15. Testing

```bash
cd ml && python -m pytest tests            # 14 tests: data generation, cleaning, validation, leakage, bundle
cd backend && python -m pytest             # 39 tests: auth, RBAC, full student journey, faculty, admin, ML services
cd frontend && npm test                    # 18 tests: formatting rules, API client, charts, components, login/register flows
cd frontend && npm run test:e2e            # 4 Playwright journeys in Microsoft Edge against a freshly seeded stack (ports 8001/5174)
```

End-to-end (Playwright) journeys run in a real browser against an isolated, freshly seeded backend: landing page + live model + model card;
**a brand-new student registering and completing all five onboarding steps through the UI** to the first-prediction reveal; Priya's
dashboard → SHAP explanation → what-if → completing a plan task → weekly report; faculty analytics → search → consent-gated drill-down.
CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs every suite, a lint pass, an `alembic check`, and the backend suite on MySQL 8.4.

The backend journey test drives the real API and model end-to-end: register → join class → enter data → onboarding →
prediction with additive SHAP → recommendations → plan task completion → meaningful change triggers recalculation and a
critical attendance alert → what-if → weekly report PDF → dashboard and progress.

## 16. Deployment

- **Docker Compose** (MySQL 8.4 + API + nginx-served SPA): `cp .env.example .env && docker compose up --build` → http://localhost:8080.
- Production guidance (managed MySQL, secrets, HTTPS, workers, scheduled jobs, model updates, cloud mapping for AWS/GCP/Azure):
  [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## 17. Limitations

- **Synthetic training data.** The shipped model is trained on a documented, reproducible *synthetic* dataset. Its metrics
  show the pipeline works; they are **not** evidence of accuracy for real students. Retrain on institutional, consented data before real use.
- Inputs such as study hours are partly self-reported.
- Subjects are predicted independently; the "pass every subject" probability multiplies them (a conservative estimate).
- SHAP contributions and what-if results describe associations learned from data, not causal effects.
- WhatsApp delivery needs a WhatsApp Business provider (not included); without SMTP/provider credentials notifications are recorded as `logged`.
- Rate limiting is in-process (use Redis when running multiple API instances).
- MySQL: the same models/migrations target MySQL 8, and CI runs the migrations, demo seed and full backend suite on a MySQL 8.4 service; the development machine itself had no MySQL, so local verification used SQLite.
- The pickled model is tied to the pinned scikit-learn/NumPy versions in `backend/requirements.txt`; retrain after upgrading them.

## 18. Future scope

ERP/LMS integration and automatic attendance/marks import (the feature builder already works from dated records) ·
multiple semesters and institutions (`institutions` table and per-class curricula exist) · parent/guardian portal (new role) ·
mobile app (the API is client-agnostic) · LLM study assistant grounded in the student's explanation and plan ·
topic-level assessments feeding the model · exam timetable and calendar sync · personalised question generation and mock tests ·
recommendation feedback loops using the stored `helpful` signals · scheduled retraining on recorded actual results.

---
Licensed under the [MIT License](LICENSE). Predictions are AI-generated estimates based on available academic data and are not guaranteed outcomes.
