# Architecture

This document explains how Kairos is put together and why. For the ML internals see
[ML_DOCUMENTATION.md](ML_DOCUMENTATION.md); for endpoints see [API_DOCUMENTATION.md](API_DOCUMENTATION.md).

## 1. System context

```mermaid
flowchart TB
  student([Student]) -- browser / mobile web --> spa
  faculty([Faculty]) --> spa
  admin([Administrator]) --> spa
  spa[React SPA] -- HTTPS JSON /api/v1 --> api[FastAPI API]
  api --> db[(MySQL 8)]
  api --> artifacts[(Model artifacts<br/>ml/models/&lt;version&gt;)]
  api -. SMTP .-> mail[(Email provider)]
  api -. outbox .-> wa[(WhatsApp Business provider<br/>— future)]
  trainer[Training pipeline<br/>python -m kairos_ml.training.train] --> artifacts
  db -. export-training-data .-> trainer
```

* The **SPA** is static files (served by nginx in Docker) that talk only to `/api/v1`.
* The **API** is stateless apart from the database and the in-memory model bundle; it can be scaled horizontally.
* **Training** is an offline batch job. It writes versioned artifacts that the API registers and an administrator activates.

## 2. Backend layering

```
api/routes/*        HTTP: parsing, response models, status codes, auth dependencies (no business logic)
   │
services/*          use-cases: prediction lifecycle, plans, alerts, notifications, achievements, auth, academic data
   │      ╲
   │       analytics/ (risk, subject priority, faculty aggregates)   recommendations/ (engine)   reports/ (weekly + PDF)
   │
ml/                 registry (load/activate artifacts), feature_builder (DB → features, as-of dates), narrative (SHAP → language)
   │
models/ + db/       SQLAlchemy ORM, sessions        kairos_ml (shared package): feature contract, bundle.predict/explain
```

Cross-cutting: `core/config` (pydantic-settings), `core/thresholds` (every decision threshold with defaults, ranges and
descriptions), `core/errors` (uniform error envelope `{"error": {code, message, details}}`), `core/rate_limit`,
request-ID + security-header middleware, structured logging.

## 3. The prediction lifecycle

```mermaid
sequenceDiagram
  autonumber
  participant UI as SPA
  participant API as Academic-data route
  participant AC as academic_service
  participant PS as prediction_service
  participant FB as feature_builder
  participant M as Model bundle
  participant E as Engines
  UI->>API: POST /academic-data/subjects/{id}/attendance
  API->>AC: validate ownership + values, upsert snapshot
  API->>PS: maybe_recalculate(student)
  PS->>FB: build_contexts(student, today)
  FB-->>PS: features per subject (+ context: counts, days to exam, logs)
  PS->>PS: detect_changes(latest snapshot, new features, thresholds)
  alt meaningful change
    PS->>M: predict(rows) → score, interval, P(pass)
    PS->>M: explain(rows) → exact SHAP
    PS->>E: risk + priority + flags (subject_analysis)
    PS->>E: recommendations (counterfactual re-scoring)
    PS->>E: alerts (compare with previous run; dedupe/cooldown) → outbox
    PS->>E: achievements
    PS-->>API: RecalcResult(triggered, prediction_id, changes)
  else below thresholds
    PS-->>API: RecalcResult(triggered = false)
  end
  API-->>UI: {item, recalculation}
  UI->>UI: toast "Prediction recalculated" + invalidate cached queries
```

Key rules:

* **Feature snapshot.** Every subject prediction stores the exact model inputs and context used (`subject_predictions.features`).
  Change detection compares against it, explanations can be recomputed from it, and faculty aggregates read from it —
  so analytics never re-derive features differently.
* **Meaningful change** thresholds per input (e.g. attendance ±2 pts, assignments ±5 pts, study ±1 h/week) are admin-configurable.
* **Coalescing.** Manual/data-change runs within `recalc_coalesce_minutes` supersede the previous one (`is_superseded`) so a burst of edits
  produces one history point.
* **As-of dates.** The feature builder only reads records dated on or before `as_of`; the demo seed uses this to replay ten weeks of history
  through the real model.
* **Lazy explanations.** Bulk runs may skip SHAP (≈0.1 s per subject); explanations are computed on first view if the same model version is active.

## 4. Engines

| Engine | Module | Inputs → outputs |
|---|---|---|
| Risk | `analytics/subject_analysis.py` | score, P(pass), thresholds → low/medium/high per subject; overall from P(pass all), count of high-risk subjects and overall score |
| Subject priority | same | 0.40·fail risk + 0.25·gap to target + 0.15·exam urgency + 0.10·controllable deficits + 0.10·credit weight → ranked subjects with reason flags |
| Recommendations | `recommendations/engine.py` | features, risk, priority, weak topics, exam dates, weekly budget → ranked actions; impacts from re-scoring counterfactual inputs with the model |
| Study plan | `services/plan_service.py` | budget, study days, session length, priority^1.3 allocation (6% floor), topic confidence, exam dates → 7-day schedule |
| Alerts | `services/alert_service.py` | current vs previous prediction + data thresholds → alerts; dedupe key + cooldown + severity escalation + per-run cap |
| Reports | `reports/weekly.py`, `reports/pdf.py` | week window → snapshot JSON (prediction, changes, subjects, study, plan completion, alerts, badges, highlights) + PDF |
| Faculty analytics | `analytics/faculty.py` | latest prediction per student (window function) → KPIs, risk mix, subject stats, weekly trends, attention list, anonymised scatter |
| Achievements | `services/achievement_service.py` | events → badges (first forecast, full picture, on the rise, out of the red, momentum, plan keeper, front row, clean slate, study circle) |

## 5. Data model

32 tables in five areas. Primary keys are surrogate integers; every relationship is a foreign key with an explicit
`ON DELETE` behaviour; CHECK constraints enforce domains (marks ≤ maximum, attended ≤ held, confidence 1–5, …).

```mermaid
erDiagram
  roles ||--o{ users : has
  users ||--o| student_profiles : "is"
  users ||--o| faculty_profiles : "is"
  users ||--o{ refresh_tokens : sessions
  institutions ||--o{ class_sections : runs
  class_sections ||--o{ class_subjects : curriculum
  subjects ||--o{ class_subjects : "taught in"
  subjects ||--o{ topics : units
  faculty_profiles ||--o{ faculty_classes : "assigned to"
  class_sections ||--o{ faculty_classes : ""
  class_sections ||--o{ student_profiles : enrols
  student_profiles ||--o{ student_subjects : takes
  subjects ||--o{ student_subjects : ""
  student_subjects ||--o{ academic_records : "internal assessments"
  student_subjects ||--o{ attendance_records : "cumulative snapshots"
  student_subjects ||--o{ assignment_records : "cumulative snapshots"
  student_subjects ||--o{ study_records : "study log"
  student_subjects ||--o| exam_results : "actual result"
  student_profiles ||--o{ previous_performance : history
  student_profiles ||--o{ topic_ratings : confidence
  model_versions ||--o{ predictions : produced
  student_profiles ||--o{ predictions : runs
  predictions ||--o{ subject_predictions : "per subject"
  subject_predictions ||--o{ prediction_explanations : SHAP
  student_profiles ||--o{ recommendations : receives
  student_profiles ||--o{ study_plans : plans
  study_plans ||--o{ study_plan_tasks : tasks
  study_plan_tasks |o--o| study_records : "logs time"
  student_profiles ||--o{ alerts : warned
  alerts ||--o{ notification_outbox : delivered
  student_profiles ||--o{ weekly_reports : reports
  student_profiles ||--o{ achievements : badges
  users ||--o{ access_logs : "audited access"
```

Other tables: `app_settings` (admin-editable thresholds).

Design notes

* **Snapshots, not overwrites.** Attendance and assignments are cumulative snapshots (one per day per subject) so history and
  as-of computations are possible; internal assessments are individual rows; study time is a log.
* **Indexes** on every foreign key used in lookups plus composite indexes for the hot paths: `(student_id, created_at)` on predictions,
  `(student_subject_id, date)` on all academic tables, `(student_id, is_read)` and `(student_id, dedupe_key, created_at)` on alerts.
* **Portable enums** (VARCHAR + CHECK) work identically on MySQL and SQLite; all identifiers ≤ 64 chars (MySQL limit).
* Migrations: Alembic (`database/migrations`), verified with `alembic check` and rendered to MySQL SQL in offline mode.

## 6. Authentication, authorization and privacy

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as /auth
  B->>A: POST /auth/login {email, password}
  A->>A: bcrypt verify (dummy hash when user unknown → no timing oracle), rate limit
  A-->>B: access JWT (30 min, in memory) + Set-Cookie refresh (httpOnly, SameSite=Lax, path=/api/v1/auth)
  B->>A: any request with Authorization: Bearer
  Note over B,A: on 401 → POST /auth/refresh (single-flight) → rotated refresh + new access
  B->>A: replay of an already-rotated refresh token
  A-->>B: 401 and the whole token family is revoked (theft detection)
```

* Roles: **student**, **faculty** (self-registration requires an institution invite code), **admin** (cannot self-register).
* Every route declares its role through dependencies (`CurrentStudent`, `OnboardedStudent`, `CurrentFaculty`, `AdminUser`);
  student data access is always scoped to the authenticated student's own rows (cross-student access returns 404).
* Faculty see only classes linked in `faculty_classes`, which administrators manage in *Admin → Classes & access* (whole class = mentor, single subject = subject teacher); the attention list contains name, roll number, risk, weakest subject and reasons —
  never contact details, plans, alerts or self-ratings. Per-student drill-down requires `share_with_faculty` consent and writes `access_logs`.
* Passwords: bcrypt (12 rounds); refresh tokens stored as SHA-256 hashes; secrets come only from the environment.
* Security headers on API and nginx; strict CORS; input validation on every body (Pydantic + domain checks).

## 7. Frontend architecture

```
src/
  main.tsx            providers: QueryClient → Theme → Router → Auth → Toast
  App.tsx             lazy routes + role guards (RequireRole / GuestOnly) + onboarding gate
  layouts/AppShell    sidebar (desktop) / tab bar + sheet (mobile), alerts badge, page transitions
  pages/              landing, auth, onboarding, student/*, faculty/*, admin/*, ModelCardPage
  components/ui       design-system primitives (Button, Card, Field, Slider, Segmented, Modal, Sheet, States…)
  components/domain   RecommendationCard, AlertRow, TaskItem, MetricTile
  components/academic SubjectEditor (shared by onboarding and the data hub)
  charts/             ScoreGauge (instrument dial), Waterfall (SHAP), TrendChart, SubjectBars, RiskBar, Sparkline
  three/              IntelligenceCore (R3F scene, DOM-projected labels), HeroVisual (capability gate), NetworkFallback (SVG)
  services/           api.ts (fetch client, single-flight refresh), endpoints.ts, types.ts (mirror of API schemas)
  hooks/              useChartColors (tokens → concrete colours), useDebounced, useAfterDataChange, useTaskMutation
```

* **Transitions:** the app shell animates between pages with a *frozen outlet* — the outgoing page keeps rendering its own route during the exit animation, so the incoming page mounts exactly once (no duplicate requests, no lost input).
* **State:** server state lives in TanStack Query; mutations invalidate the affected keys (`dashboard`, `prediction`, `plan`, …).
  The access token is held in memory only.
* **Performance:** route-level code splitting; three.js is a separate chunk loaded only for the landing hero on capable devices
  (≥4 cores, WebGL, ≥768 px, no reduced-motion) and its render loop pauses when off-screen; charts animate once.
* **Accessibility:** semantic landmarks, skip link, labelled controls, focus-visible rings, focus-trapped dialogs, `aria-live`
  toasts, text equivalents for charts, `prefers-reduced-motion` honoured globally.

## 8. Scaling and operations

* Stateless API → run multiple Uvicorn workers/instances behind a load balancer; move rate limiting to Redis when doing so.
* SHAP is the most expensive operation (~0.1 s per subject); it runs only for user-triggered predictions and lazily otherwise.
  A task queue (Celery/RQ/Cloud Tasks) is the next step if traffic grows.
* Scheduled jobs (`python -m app.cli recalculate-all`, `weekly-reports`) are designed for cron / Cloud Scheduler.
* Model updates: train → artifact appears in the registry → admin activates → new predictions record the new `model_version_id`.
