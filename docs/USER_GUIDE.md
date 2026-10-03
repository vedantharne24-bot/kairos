# Kairos user guide

This guide walks through every feature in the order a student meets them (awareness → consideration → decision →
onboarding → usage → loyalty), then covers the faculty and admin consoles and the operator commands.

> Every score in Kairos is an **estimate** from a machine-learning model trained on synthetic data. It shows likely
> outcomes and what drives them. It does not guarantee a result.

---

## 0. Start the project

### Option A: local (SQLite)

```bash
./scripts/setup.ps1        # Windows; ./scripts/setup.sh on macOS/Linux. Run once.
./scripts/dev.ps1          # starts the API on :8000 and the web app on :5173
```

Setup creates the virtual environment, installs dependencies, trains the model if it is missing, creates the database,
seeds the demo data and runs `npm install`. It is safe to run again.

To start the two servers by hand:

```bash
cd backend && python -m uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

| What | URL |
|---|---|
| Web app | http://localhost:5173 |
| API (Swagger) | http://localhost:8000/docs |
| API health / model status | http://localhost:8000/health |
| Public model card | http://localhost:5173/model |

### Option B: Docker (MySQL 8.4)

```bash
cp .env.example .env       # then set MYSQL_PASSWORD, MYSQL_ROOT_PASSWORD and JWT_SECRET
docker compose up --build  # open http://localhost:8080
```

### Demo accounts (fictional people, password `Kairos@2026`)

| Role | Email |
|---|---|
| Student (Priya, the persona) | `priya.sharma@student.example.com` |
| Faculty: mentor of TE-COMP-A, teaches OS to TE-COMP-A/B | `meera.deshpande@faculty.example.com` |
| Faculty: mentor of TE-COMP-B and SE-COMP-A | `rahul.joshi@faculty.example.com` |
| Admin | `admin@kairos.example.com` |

Faculty invite code for self-registration: `DIE-FACULTY-2026`.

To reset all demo data to its original state, run this from `backend/`: `python -m app.cli seed --reset`.

---

## 1. Awareness and consideration: the landing page (`/`)

| Feature | How to use it |
|---|---|
| **3D intelligence core** (hero) | Watch the animated model of your subjects. It pauses when off-screen. On devices without WebGL, or with *reduce motion* switched on, a static SVG replaces it. |
| **How it works** | A three-step explanation: add your data, get an explained estimate, follow a plan. |
| **Live model** | This runs the real trained model, not a mock-up. Choose a preset (**Slipping**, **Steady**, **Strong**) or move the sliders: attendance, internal marks, assignments completed, self-study, previous semester and subject type. The predicted score, likely range, pass probability and risk update immediately. |
| **Features** | An overview of weak-subject ranking, study plans and early warnings. |
| **Privacy** | Explains what is shared with faculty, which is nothing without your consent. |
| **Model card** (`/model`) | Held-out test metrics (MAE, coverage, fail detection), the calibration chart, feature importance (SHAP), response curves and limitations. No login is needed. |
| **Theme toggle** (sun/moon icon) | Switches between the light *Paper* theme and the dark *Ink* theme. |
| **Sign in** / **Get started** | Go to login or registration. |

## 2. Decision: create an account (`/register`)

1. Click **Get started**.
2. Under **Account type**, choose **Student** or **Faculty**.
3. Enter your full name, email and a password. The checklist below the field shows which password rules are met.
4. Faculty only: enter the **Institution invite code** (`DIE-FACULTY-2026`).
5. *Optional:* enter a **Referral code** from a classmate. Opening a link like `/register?ref=CODE` fills it in for you.
6. Click **Create account**. You are signed in straight away.

Your session stays signed in through a secure cookie that refreshes automatically. **Sign out** is at the bottom of the
sidebar.

## 3. Onboarding: five steps (`/onboarding`, new students only)

Your progress is saved after each step. If you leave, onboarding resumes where you stopped.

| Step | What to do |
|---|---|
| **1 · Profile** | Choose your **Class** (for example TE-COMP-A) and enter a **Roll number**. Optionally add your **Previous semester result** (as SGPA or %). Set **Your target score per subject**. Click **Continue**. |
| **2 · Subjects** | Your class's subjects are listed (core and electives) with their exam dates. Tick the ones you take, then click **Continue with N subjects**. |
| **3 · Data** | Pick a subject on the left, then fill in its data. **Internal assessments**: choose a type, enter *Scored* and *Out of*, then **Add assessment**. **Attendance**: lectures attended and held, then **Save attendance**. **Assignments**: completed and given so far, then **Save**. **Study time**: your typical weekly hours, then **Save estimate**. **Topic confidence**: rate each unit. Click **Next subject →** to move on. You need data for at least one subject; anything missing is handled honestly, with lower reliability. Click **Continue**. |
| **4 · Preferences** | Set your weekly self-study time, study days and session length (45/60/90 min). Set alerts: **Email alerts**, **WhatsApp-style alerts** (requires a mobile number) and whether to share detailed predictions with your faculty mentor (consent). Click **Continue**. |
| **5 · Review** | Check the summary, then click **Generate my prediction**. |

When it finishes you see the **first-prediction reveal**: your overall estimate with a gauge and likely range. Click
**Show me** to open the full explanation.

## 4. Usage: student workspace (`/app`)

Navigation: **Overview · Insight · Study plan · Academic data · Progress · Alerts · Reports · Profile**. On a phone the bottom tab
bar shows **Overview · Insight · Study · Academic · More**.

### 4.1 Overview

Your dashboard, with numbered cards:

1. **Overall prediction**: a credit-weighted score out of 100, the likely range (80% interval), pass probability, risk
   level and change *vs previous*. **Recalculate** reruns the model now. Kairos also recalculates automatically whenever a
   meaningful change is saved.
2. **Needs attention first**: your highest-priority subject and why it was flagged.
3. **Your next best actions**: the top recommendations. **All actions →** opens the complete list.
4. **Subject performance**: predicted score per subject, in priority order.
5. **Trajectory**: how your prediction has moved over the semester.
6. **Today's plan**: today's study sessions. If your priorities have changed since the plan was made, a banner offers
   **Refresh it**.
7. **Early warnings**: your unread alerts.

The **Countdown** card shows the days left until each exam. The KPI tiles show attendance, internal marks, assignments and
self-study.

### 4.2 Insight: "Why this prediction?"

- **Prediction scope** (switcher at the top): **Overall**, or any single subject.
- **01 · Your current trajectory**: score, likely range, pass probability, reliability, and *Since the previous
  prediction*.
- **02 · What's influencing your prediction?**: a SHAP waterfall that starts from a *Typical student* baseline and adds each
  factor's push up or down in marks. **Click a bar** to highlight that factor and read its plain-language explanation.
- **03 · What if…** (one subject only): drag the sliders for attendance, internal marks (including upcoming tests),
  assignments and weekly self-study. *With these changes* shows the new estimate. **Reset to my current data** undoes the
  changes. Nothing is saved, so you can experiment freely.
- **04 · Subject breakdown**: every subject with its risk and *Why this subject is flagged*. Priority combines fail risk,
  the gap to your target, exam proximity, fixable gaps and credits.
- **05 · Your next best actions**: ranked recommendations. **How** expands the concrete steps. **Done** marks one complete.
  **Dismiss** hides it for a week. 👍/👎 (*Helpful?*) records feedback.

### 4.3 Study plan

- If you have no plan yet, click **Generate my plan**. It builds a 7-day plan from your weekly hours, study days, session
  length, weak subjects and low-confidence topics.
- **Tick a session** to mark it done. A *Topic confidence* prompt appears so you can say how well it went, and this feeds
  your next prediction.
- The **…** menu on a session offers **Move to** (another day), **Duration**, and **Remove task**.
- **Add task** opens *Add a study task*: choose a subject, task, day and duration (for example "Solve 2018 question paper").
- **Regenerate** rebuilds the plan from your latest data. Do this after changing preferences.
- The *By subject* view shows planned and completed time for each subject.

### 4.4 Academic data

This page holds the model's inputs, in plain terms. Pick a subject, then edit any section:

- **Internal assessments**: add unit tests, assignments, labs and so on, or delete an entry.
- **Attendance**: cumulative attended and held, then **Save attendance**. The bar turns orange below 75%.
- **Assignments**: completed and given so far, then **Save**.
- **Study time**: your typical weekly estimate (**Save estimate**), or log a real session with **Log today** (duration and an
  optional topic).
- **Prerequisite subject (optional)**: your exam percentage in the subject this one builds on.
- **Topic confidence**: rate each unit. Weak topics are prioritised in your plan.
- **Earlier semesters**: add past results (semester, format, value), then **Save result**. You can also update backlogs.
- **Add subjects**: enrol in an elective you skipped during onboarding.

Each save that changes something meaningfully **recalculates your prediction**. A "Prediction recalculated" toast confirms
this, and new early warnings are raised if a threshold is crossed.

**Early-warning demo:** sign in as Priya, open **Academic data → Operating Systems**, set Attendance to **22 attended / 40
held**, and click **Save attendance**. **Alerts** then shows a critical *"Operating Systems attendance at 55%"* and
*"Overall risk rose to HIGH"*. Run `seed --reset` afterwards to restore the demo data.

### 4.5 Progress (loyalty)

- **Overall trajectory**: your full prediction history. **Compare subjects** overlays individual subjects.
- **Achievements**: badges earned for consistency, follow-through and improvement. Locked badges show their condition.
- **Hours logged per week**: from your study log and completed plan sessions.
- **Weekly plans**: how much of each week's plan you completed.
- **Predicted vs actual**: once a subject's exam date has passed, enter your real score and click **Save**. Kairos shows how
  far off its estimate was. Before the exam, the field is locked and labelled *after the exam*.
- **Invite classmates**: **Copy** or **Share** your referral link. It shares only a sign-up link, never your marks.

### 4.6 Alerts

- Early warnings for low attendance, low assignment completion, prediction drops, rising risk, falling study activity and
  at-risk subjects with an exam approaching.
- Use **Filter alerts** to show All, Unread, Critical, Warning or Info. Use **Mark as read** / **Mark as unread** on each
  alert, or **Mark all read**.
- Repeats are suppressed for the cooldown period unless the severity increases. The thresholds are set by your
  institution's admin.
- Alerts are also sent by email when SMTP is configured; otherwise they are logged.

### 4.7 Reports

- A weekly progress report is created automatically. **Generate this week's** builds one immediately from your latest data.
- Open a report to read its one-page summary: score change, subject table, risks, plan follow-through and next actions.
- **Print** prints it. **Download PDF** saves a formatted PDF.

### 4.8 Profile

- **Account**: full name, roll number and mobile number. Email and class are read-only.
- **Goal**: target score per subject.
- **Study preferences**: weekly self-study budget, study days and session length. Regenerate your plan afterwards to apply
  them.
- **Notifications**: email and WhatsApp-style alerts.
- **Privacy**: *Share subject-level details with my faculty mentor*. Turning this off hides your details from faculty
  immediately.
- **Appearance**: theme **Paper** (light) or **Ink** (dark).
- Click **Save changes** to apply.

## 5. Faculty console (`/faculty`)

Sign in as `meera.deshpande@faculty.example.com`. Faculty see only the classes or subjects an admin has assigned them.

**Filters** (shared by all three pages):

- **Class**
- **Subject**: *All subjects* or one subject
- **Risk filter**: All / High / Medium / Low
- **Trend period**: 4, 8 or 12 weeks
- **Class report**: downloads a PDF of the filtered class

**Class overview**:

- KPI tiles: students, average predicted score, average attendance, assignments.
- Risk distribution.
- *Attendance, assignment completion and internal marks over time*.
- An anonymised scatter (*each dot is one student-subject*).
- *Lowest average predicted score* subjects.

**Subjects** (*Where the class is struggling*): an average-predicted-score bar chart with the pass mark at 40, plus one
card per subject, weakest first. Each card shows the average prediction, risk mix, attendance, internal marks, assignments,
study hours and exam date.

**Students** (the attention list):

- Search by name or roll number.
- Students are listed when their prediction dropped sharply in the last 14 days, their attendance is low, or they are at
  high risk.
- **Details** opens a student's subject-level breakdown, but only when the student has given consent. Every view is
  recorded in the audit log. Students without consent show **Private** and appear only in aggregates.

## 6. Admin console (`/admin`)

Sign in as `admin@kairos.example.com`.

- **Thresholds**: every rule the system uses, grouped as follows. Change values within the allowed range and click
  **Save (n)**.

  | Group | Defaults |
  |---|---|
  | **Risk levels** | High risk below 70% pass probability or 45 marks. Medium risk below 90% or 60 marks. |
  | **Early warnings** | Attendance warning below 75% and critical below 65%. Assignment warning below 60%. Subject drop warning at 5 marks and critical at 10. Overall drop warning at 3 marks. Study drop ratio 0.5. Exam window 14 days. Cooldown 7 days. Maximum 5 alerts per prediction. |
  | **Predictions** | Coalesce window 10 min, plus the "meaningful change" triggers that start automatic recalculation. |
  | **Faculty** | Attention-list rules. |
  | **Reports** | Report frequency, 7 days. |

- **Classes & access**: for each class, set each subject's **exam date** and **planned lectures**, then click **Save**. Exam dates drive countdowns,
  priorities and *Predicted vs actual*. To give a faculty member access, choose them under **Faculty member**, set the
  **Scope** (*Whole class (mentor)* or *<code> only (subject teacher)*) and click **Grant access**. Remove access with
  the remove button next to the assignment.
- **Models**: every registered model version with its metrics. **Activate** switches which model serves predictions.

## 7. Operator commands (run from `backend/`)

| Command | Purpose |
|---|---|
| `python -m app.cli seed --reset` | Rebuild the demo database (refused in production) |
| `python -m app.cli recalculate-all` | Refresh every student's prediction; schedule nightly |
| `python -m app.cli weekly-reports` | Generate due weekly reports; schedule weekly |
| `python -m app.cli export-training-data` | Export real outcomes (pseudonymised pre-exam features plus the actual score) for retraining. Use it only with institutional approval. |
| `python -m app.cli export-schema` | Write the MySQL DDL to `database/schema.mysql.sql` |
| `python -m kairos_ml.training.train` (from `ml/`) | Retrain. The new version appears in **Admin → Models**. |

## 8. Suggested 10-minute demo

1. Landing page → move the **Live model** sliders → open the **Model card**.
2. **Get started** → register a new student → complete onboarding → **Generate my prediction** → **Show me**.
3. On **Insight**, click a waterfall bar → try **What if…** → mark an action **Done**.
4. **Study plan** → tick a session → **Reports** → **Generate this week's** → **Download PDF**.
5. Sign in as Priya → **Overview** (10 weeks of history, Operating Systems at high risk) → **Progress**.
6. Run the early-warning demo from §4.4 → **Alerts**.
7. Sign in as Meera (faculty) → **Students** → search for Priya → **Details**.
8. Sign in as admin → **Thresholds** → **Classes & access** → **Models**.
