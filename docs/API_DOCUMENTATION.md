# API documentation

Base URL: `/api/v1` (the SPA reaches it through the Vite proxy in development and nginx in Docker).
Interactive documentation: **`/docs`** (Swagger UI) and **`/redoc`**. Machine-readable spec: [`openapi.json`](openapi.json)
(regenerate from the backend with `python -c "import json; from app.main import app; json.dump(app.openapi(), open('../docs/openapi.json','w'), indent=2)"`).

## Conventions

**Authentication.** `POST /auth/login` (or `/auth/register`) returns a short-lived JWT access token in the body and sets
an httpOnly `kairos_refresh` cookie scoped to `/api/v1/auth`. Send `Authorization: Bearer <access_token>` on every other call.
When it expires (401), call `POST /auth/refresh` with the cookie to receive a new access token; the refresh token rotates on
every use and replaying an old one revokes the whole session family.

**Roles.** `student`, `faculty`, `admin`. "Student (onboarded)" endpoints additionally require the student to have joined a
class (otherwise `422` with `details.onboarding_required = true`). Students can only ever see or modify their own rows —
another student's record IDs return `404`.

**Errors.** Every error uses one envelope:

```json
{ "error": { "code": "validation_error", "message": "Some fields are invalid.",
             "details": [{ "field": "lectures_attended", "message": "Lectures attended cannot exceed lectures held" }] } }
```

| Status | `code` | When |
|---|---|---|
| 400 | `bad_request` | Generic client error |
| 401 | `not_authenticated` | Missing/expired/invalid token, wrong credentials |
| 403 | `forbidden` | Wrong role, unassigned class, student withheld consent, missing faculty invite code |
| 404 | `not_found` | Resource doesn't exist *or isn't yours* |
| 409 | `conflict` | Duplicate email, roll number already taken |
| 422 | `validation_error` | Schema or domain validation failed (field-level `details`) |
| 429 | `rate_limited` | Login / registration / demo limits (`details.retry_after_seconds`) |
| 503 | `service_unavailable` | No trained model loaded |

**Timestamps** are UTC ISO-8601 with `Z`; calendar dates (`YYYY-MM-DD`) are in the institution time zone.

**Automatic recalculation.** Every academic-data write returns

```json
{ "item": { "...": "the saved record" }, "recalculation": { "triggered": true, "prediction_id": 812, "changes": ["Operating Systems: attendance"] } }
```

`triggered` is true only when the change crossed an admin-configured threshold (e.g. attendance ±2 points).

## Endpoints

### auth

| Method | Path | Access | Description |
|---|---|---|---|
| `POST` | `/auth/register` | public / any | Create a student account (or a faculty account with an institution invite code). |
| `POST` | `/auth/login` | public / any | Login |
| `POST` | `/auth/refresh` | public / any | Exchange the httpOnly refresh cookie for a new access token (the refresh token rotates). |
| `POST` | `/auth/logout` | public / any | Logout |
| `GET` | `/auth/me` | authenticated | Me |

### meta

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/health` | public | Health |
| `GET` | `/meta/classes` | public | Classes |
| `GET` | `/meta/classes/{class_id}/curriculum` | public | Curriculum |

### students

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/students/me/profile` | student | Get Profile |
| `PATCH` | `/students/me/profile` | student | Update Profile |
| `POST` | `/students/me/class` | student | Onboarding step 1: choose class + roll number; enrols the class's core subjects. |
| `POST` | `/students/me/onboarding/complete` | student (onboarded) | Final onboarding step: generates the first prediction, study plan and weekly report. |
| `GET` | `/students/me/dashboard` | student (onboarded) | Dashboard |
| `GET` | `/students/me/progress` | student (onboarded) | Progress |
| `GET` | `/students/me/previous-performance` | student | Previous Performance |
| `PUT` | `/students/me/previous-performance` | student | Upsert Previous Performance |
| `DELETE` | `/students/me/previous-performance/{record_id}` | student | Delete Previous Performance |
| `PUT` | `/students/me/results/{subject_id}` | student (onboarded) | Record the actual end-semester result (used for accuracy tracking and future retraining). |
| `GET` | `/students/me/referral` | student | Referral |

### academic-data

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/academic-data/subjects` | student (onboarded) | All enrolled subjects with their current data, completeness and topics. |
| `GET` | `/academic-data/available-subjects` | student (onboarded) | Available Subjects |
| `PUT` | `/academic-data/subjects/{subject_id}/enrolment` | student (onboarded) | Set Enrolment |
| `PATCH` | `/academic-data/subjects/{subject_id}` | student (onboarded) | Self-reported weekly study hours and prerequisite subject marks. |
| `GET` | `/academic-data/subjects/{subject_id}/assessments` | student (onboarded) | List Assessments |
| `POST` | `/academic-data/subjects/{subject_id}/assessments` | student (onboarded) | Add Assessment |
| `PATCH` | `/academic-data/assessments/{record_id}` | student (onboarded) | Update Assessment |
| `DELETE` | `/academic-data/assessments/{record_id}` | student (onboarded) | Delete Assessment |
| `GET` | `/academic-data/subjects/{subject_id}/attendance` | student (onboarded) | Attendance History |
| `POST` | `/academic-data/subjects/{subject_id}/attendance` | student (onboarded) | Save cumulative attendance (attended / held so far). One snapshot per day; re-saving updates it. |
| `DELETE` | `/academic-data/attendance/{record_id}` | student (onboarded) | Delete Attendance |
| `GET` | `/academic-data/subjects/{subject_id}/assignments` | student (onboarded) | Assignment History |
| `POST` | `/academic-data/subjects/{subject_id}/assignments` | student (onboarded) | Record Assignments |
| `DELETE` | `/academic-data/assignments/{record_id}` | student (onboarded) | Delete Assignments |
| `GET` | `/academic-data/subjects/{subject_id}/study-logs` | student (onboarded) | Study Logs |
| `POST` | `/academic-data/subjects/{subject_id}/study-logs` | student (onboarded) | Log Study |
| `DELETE` | `/academic-data/study-logs/{record_id}` | student (onboarded) | Delete Study Log |
| `PUT` | `/academic-data/topics/{topic_id}/rating` | student (onboarded) | Self-assessed topic confidence (1-5). Feeds weak-subject reasons, recommendations and the plan. |

### predictions

| Method | Path | Access | Description |
|---|---|---|---|
| `POST` | `/predictions` | student (onboarded) | Run the model on the student's current data and store a new prediction. |
| `GET` | `/predictions/latest` | student (onboarded) | Latest |
| `GET` | `/predictions/history` | student (onboarded) | History Query: `limit`. |
| `POST` | `/predictions/what-if` | student (onboarded) | Simulate changes to actionable inputs for one subject. Nothing is stored. |
| `GET` | `/predictions/{prediction_id}` | student (onboarded) | Get One |

### recommendations

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/recommendations` | student (onboarded) | List Recommendations Query: `status`. |
| `PATCH` | `/recommendations/{rec_id}` | student (onboarded) | Mark done / dismiss / restore, and record whether it was helpful (feedback loop). |

### study-plans

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/study-plans/current` | student (onboarded) | Current |
| `POST` | `/study-plans/generate` | student (onboarded) | Build a fresh 7-day plan from the latest prediction (the previous plan is archived). |
| `PATCH` | `/study-plans/tasks/{task_id}` | student (onboarded) | Complete / un-complete / skip, reschedule, resize or rename a task. Completing logs study time. |
| `DELETE` | `/study-plans/tasks/{task_id}` | student (onboarded) | Delete Task |
| `POST` | `/study-plans/current/tasks` | student (onboarded) | Add Task |

### alerts

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/alerts` | student (onboarded) | List Alerts Query: `unread_only, limit`. |
| `GET` | `/alerts/count` | student (onboarded) | Count |
| `PATCH` | `/alerts/{alert_id}/read` | student (onboarded) | Mark Read Query: `read`. |
| `POST` | `/alerts/read-all` | student (onboarded) | Read All |

### reports

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/reports/weekly` | student (onboarded) | List Weekly |
| `POST` | `/reports/weekly/generate` | student (onboarded) | Generate (or refresh) the report for the current week from live data. |
| `GET` | `/reports/weekly/{report_id}` | student (onboarded) | Get Weekly |
| `GET` | `/reports/weekly/{report_id}/pdf` | student (onboarded) | Weekly Pdf |
| `GET` | `/reports/class/{class_id}` | faculty (assigned class) | Class Report |
| `GET` | `/reports/class/{class_id}/pdf` | faculty (assigned class) | Class Report Pdf |

### analytics

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/analytics/faculty/classes` | faculty (assigned class) | Classes |
| `GET` | `/analytics/faculty/classes/{class_id}/overview` | faculty (assigned class) | Overview Query: `subject_id, risk`. |
| `GET` | `/analytics/faculty/classes/{class_id}/subjects` | faculty (assigned class) | Subjects Query: `risk`. |
| `GET` | `/analytics/faculty/classes/{class_id}/trends` | faculty (assigned class) | Trends Query: `weeks, subject_id`. |
| `GET` | `/analytics/faculty/classes/{class_id}/attention` | faculty (assigned class) | Students requiring attention, with the reasons they were flagged (minimal personal data). Query: `subject_id, risk, page, page_size, q`. |
| `GET` | `/analytics/faculty/classes/{class_id}/distribution` | faculty (assigned class) | Anonymised attendance vs predicted score points. Query: `subject_id`. |
| `GET` | `/analytics/faculty/students/{student_id}` | faculty (assigned class) | Consent-gated, audited drill-down for one student in an assigned class. |

### ml

| Method | Path | Access | Description |
|---|---|---|---|
| `POST` | `/ml/demo-predict` | public (rate-limited) | Run the real model on hypothetical inputs (landing-page playground). Nothing is stored. |
| `GET` | `/ml/model-card` | public | Model card: data, selection, metrics, calibration, explainability and limitations. |

### admin

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/admin/settings` | admin | Get Settings  |
| `PUT` | `/admin/settings` | admin | Update decision thresholds (risk levels, alert rules, recalculation sensitivity, report cadence). |
| `GET` | `/admin/models` | admin | Models |
| `POST` | `/admin/models/{version_id}/activate` | admin | Activate |
| `GET` | `/admin/overview` | admin | Overview |
| `GET` | `/admin/classes` | admin | Classes with their curriculum (exam dates, planned lectures) and faculty assignments. |
| `PATCH` | `/admin/class-subjects/{class_subject_id}` | admin | Set a subject's exam date / planned lectures for a class (drives countdowns, urgency and plans). |
| `GET` | `/admin/faculty` | admin | Faculty |
| `POST` | `/admin/faculty-assignments` | admin | Grant a faculty member access to a class (whole class = mentor; one subject = subject teacher). |
| `DELETE` | `/admin/faculty-assignments/{assignment_id}` | admin | Remove a manual grant (timetable-driven access returns 409). |
| `GET` | `/admin/integration` | admin | College ERP connection, linked counts, change-feed cursor, last check and the recent sync audit trail. |
| `POST` | `/admin/integration/sync` | admin | Run a sync now: `{"mode": "changes"}` drains the change feed, `{"mode": "full"}` re-imports everyone. |

### college

When a college ERP is connected (`COLLEGE_API_URL` + `COLLEGE_API_KEY`), academic records are imported, not entered. Writes to
college-managed data for a linked student (assessments, attendance, assignments, enrolment, previous results, prerequisite
marks, class) return **409** with `details.managed_by = "college"`; exam-date edits and removal of timetable access return
409 for admins.

**Student sign-up through the college** (the only way to create a student account while a college is connected —
`POST /auth/register` with `role: "student"` then returns 403 with `details.college_signup = true`):

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/meta/college` | public | `{enabled, institution}` — whether students sign up with their PRN. |
| `POST` | `/auth/register/college/start` | public (rate-limited) | `{prn, full_name}` → if they match a college record, a one-time code goes to the college email; returns `{challenge_id, sent_to (masked), expires_in_seconds}`. 404 if not in the records, 409 (`details.sign_in`) if that PRN already has an account. |
| `POST` | `/auth/register/college/verify` | public (rate-limited) | `{challenge_id, code, password, referral_code?}` → creates the account **with the college email and name from the ERP**, links the PRN, imports every record, and signs in (same response and refresh cookie as `/auth/login`). The password is checked before the code is spent; if the import fails the account is not created. |

**Linking and sync for signed-in accounts:**

| Method | Path | Access | Description |
|---|---|---|---|
| `GET` | `/college/status` | any signed-in user | `{enabled, institution, linked, identifier, linked_at, synced_at}` |
| `POST` | `/college/link/start` | student, faculty | `{identifier, full_name}` (PRN or staff ID). The college emails a one-time code; returns `{challenge_id, sent_to (masked), expires_in_seconds}`. 404 if no record matches the name and ID. |
| `POST` | `/college/link/verify` | student, faculty | `{challenge_id, code}` → links the account and imports everything; returns `{status, imported}` (subjects, assessments, snapshots, assignments, results, topics rated, whether the prediction was recalculated). 409 if the PRN or staff ID is already linked. |
| `POST` | `/college/sync` | student, faculty | Pull the latest records now (normally automatic). Rate-limited. |
| `POST` | `/integrations/college/webhook` | college (HMAC) | `X-Campus-Timestamp` + `X-Campus-Signature: sha256=HMAC(secret, "<ts>.<body>")`. 202, then the change feed is processed in the background. 401 if unsigned, stale (more than 5 min) or forged. |

`GET /ready` returns 503 until the model has been warmed up after a restart (the first SHAP explanation compiles code), then
200. Use it for load-balancer readiness. `GET /health` is liveness.

The college side of the contract (`/api/v1` on the ERP, header `X-API-Key`) is documented at http://localhost:8100/api/docs
and summarised in [`college/README.md`](../college/README.md).

## Examples

Sign in and fetch the latest prediction:

```bash
curl -c cookies.txt -X POST http://localhost:8000/api/v1/auth/login   -H "Content-Type: application/json"   -d '{"email":"priya.sharma@student.example.com","password":"Kairos@2026"}'
# → {"access_token":"eyJ…","token_type":"bearer","expires_in":1800,"user":{…}}

curl http://localhost:8000/api/v1/predictions/latest -H "Authorization: Bearer eyJ…"
```

Abridged prediction response:

```json
{
  "id": 686, "model_version": "kairos-v1.0.0", "trigger": "seed",
  "overall": { "score": 64.2, "interval_low": 55.3, "interval_high": 73.0, "pass_probability": 0.71,
               "risk_level": "medium", "reliability": "high", "base_value": 56.9, "target_score": 80 },
  "summary": "Based on your current data, you are on track for about 64/100 (likely between 55 and 73). …",
  "factors": [{ "feature": "internal_pct", "label": "Internal marks", "contribution": 3.1, "direction": "positive",
                "sentence": "Lifts your overall prediction by about 3.1 marks — most in Database Management Systems." }],
  "subjects": [{
    "subject": { "code": "OS", "name": "Operating Systems", "credits": 4 },
    "predicted_score": 42.9, "interval_low": 34.1, "interval_high": 51.8, "pass_probability": 0.71,
    "risk_level": "high", "priority_rank": 1,
    "flags": [{ "code": "low_attendance", "label": "Attendance below 75%", "detail": "27 of 39 lectures attended (69%)." }],
    "explanation": { "base_value": 56.8, "factors": [{ "feature": "internal_pct", "display_value": "50.0%", "contribution": -4.7,
                     "sentence": "Your internal marks (50.0%) are holding this prediction back — they carry the most weight in the model." }] }
  }],
  "disclaimer": "AI-generated estimate based on the academic data available today. It is not a guarantee …"
}
```

What-if simulation (nothing is stored):

```bash
curl -X POST http://localhost:8000/api/v1/predictions/what-if -H "Authorization: Bearer eyJ…"   -H "Content-Type: application/json" -d '{"subject_id": 2, "study_hours_per_week": 6, "attendance_pct": 90}'
# → {"baseline":{"predicted_score":42.9,…},"scenario":{"predicted_score":50.7,"risk_level":"medium",…},"delta":7.8,…}
```

Public demo prediction (rate-limited to 60/min per IP, nothing stored):

```bash
curl -X POST http://localhost:8000/api/v1/ml/demo-predict -H "Content-Type: application/json"   -d '{"internal_pct":64,"attendance_pct":82,"assignment_completion_pct":80,"study_hours_per_week":3,"previous_sem_pct":66,"subject_category":"theory"}'
```
