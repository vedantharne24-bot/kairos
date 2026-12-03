# Kairos user guide

This guide walks through every feature in the order people meet them. It starts with the college's own systems
(where teachers record attendance, marks and assignments), then follows the student journey in Kairos (awareness →
consideration → decision → onboarding → usage → loyalty), then the faculty and admin consoles and the operator commands.

> **Nothing academic is typed into Kairos.** Marks, attendance, assignments and results are recorded once, by
> teachers, in the college's systems. Kairos reads them automatically after a student links their college record.

> Every score in Kairos is an **estimate** from a machine-learning model trained on synthetic data. It shows likely
> outcomes and what drives them. It does not guarantee a result.

---

## 0. Start the project

Three apps run together:

| App | Port | What it is |
|---|---|---|
| **College ERP** ("DIE Campus", `college/`) | 8100 | The college's own systems: Student Information System and Assignment Portal |
| **Kairos API** (`backend/`) | 8000 | Predictions, explanations, plans, alerts; syncs from the college |
| **Kairos app** (`frontend/`) | 5173 | What students, faculty and admins use |

### Option A: local (SQLite)

```bash
./scripts/setup.ps1        # Windows; ./scripts/setup.sh on macOS/Linux. Run once (add -Reset / --reset to rebuild).
./scripts/dev.ps1          # starts all three apps
```

Setup creates the virtual environment, installs everything, trains the model if it is missing, loads a 10-week demo
semester into the college ERP, and then seeds Kairos **by importing from the college** (about two minutes). It is safe to
run again.

By hand (three terminals):

```bash
cd college && python -m uvicorn campus.main:app --reload --port 8100
cd backend && python -m uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

| What | URL |
|---|---|
| Kairos app | http://localhost:5173 |
| College portals | http://localhost:8100 |
| Development mailbox (verification codes) | http://localhost:8100/dev/mailbox |
| Kairos API (Swagger) | http://localhost:8000/docs |
| College integration API (Swagger) | http://localhost:8100/api/docs |
| Kairos health / readiness | http://localhost:8000/health · http://localhost:8000/ready |
| Public model card | http://localhost:5173/model |

### Option B: Docker

```bash
cp .env.example .env       # then set the passwords and secrets
docker compose up --build  # Kairos http://localhost:8080 · college http://localhost:8100
```

### Demo accounts (fictional people, password `Kairos@2026` everywhere)

| Where | Role | Email | Notes |
|---|---|---|---|
| Kairos | Student (Priya, the persona) | `priya.sharma@student.example.com` | Linked to PRN `72241021P` |
| Kairos | Faculty | `meera.deshpande@faculty.example.com` | Staff ID `DIE-F-1042`: mentor of TE-COMP-A, teaches OS to TE-COMP-A/B |
| Kairos | Faculty | `rahul.joshi@faculty.example.com` | Staff ID `DIE-F-1077`: mentor of TE-COMP-B and SE-COMP-A |
| Kairos | Admin | `admin@kairos.example.com` | |
| College | Teacher | `meera.deshpande@faculty.example.com` | |
| College | Student | `priya.sharma@student.example.com` | |
| College | Student **not yet on Kairos** | `rohan.patil@student.example.com` | PRN `72241036H` — use him to try linking |
| College | ERP admin | `admin@campus.example.com` | |

Faculty invite code for Kairos self-registration: `DIE-FACULTY-2026`.

To reset all demo data: `./scripts/setup.ps1 -Reset` (or `python -m campus.cli seed --reset` in `college/`, then, with the
college running, `python -m app.cli seed --reset` in `backend/`).

---

## 1. The college's systems (http://localhost:8100)

This is where data is **created**. Sign in with a college account; the top bar switches between the two portals.

### 1.1 Student Information System — teachers

**My courses** lists every course you teach this semester with lectures held, average attendance, how many students are
below 75% and the exam date.

**Take attendance without a roll call**

1. Click **Start today's lecture** (optionally type a topic first on the course page).
2. Show the **6-character code** and **QR code** on the projector. The code changes with **New code** and expires after
   15 minutes.
3. Students check themselves in from their phones. The roster ticks itself as they do, and the counter shows *Checked in n/N*.
4. Click **Close lecture**. Everyone who did not check in is marked **absent automatically**.

To correct a mark later, open the lecture from **Attendance register → Correct**, change the ticks and click
**Save corrections**. You can also do a classic roll call: tick the roster and click **Save and close lecture**.

**Enter marks**

1. Course page → **Marks** tab → **New assessment** (type, title, out of, date) → **Create and enter marks**.
2. Either type marks into the grid (blank = not entered, `AB` = absent) and click **Save marks**, or
   **Import from a spreadsheet**: export two columns from Excel as CSV (`PRN,marks`), then upload it or paste the rows and
   click **Import marks**. Students are matched by PRN, and problems such as an unknown PRN or an out-of-range mark are
   listed for you.

**Students** tab: every student's attendance and marks for the course. **Classes you mentor** opens a class-wide view of
attendance by course, colour-coded below 75% and below 65%.

### 1.2 Assignment Portal — teachers

1. **Assignment Portal → New assignment**. Choose:
   - **Submission**: students upload a file or type an answer, and you grade it.
   - **Quiz**: multiple choice, **graded automatically**. Add questions and tick the correct option for each.
2. Pick the **syllabus unit**, the marks and the **due date**, then click **Publish to N students**.
3. Open an assignment to see who submitted, who is **Late** (flagged automatically) and who is **Missing**. Download
   files, then enter **Score** and **Feedback** and click **Save grades**. Quiz scores are already filled in.

### 1.3 Student Information System & Assignment Portal — students

- **Check in to a lecture**: type the code your teacher shows, or scan the QR, then click **Mark me present**.
- **My academic record**: attendance per course (with recent lectures), marks, semester results and earlier course results.
- **My assignments**: *To do*, *Overdue*, *Waiting for a grade* and *Graded*. Open one to **Submit** (file up to 10 MB
  and/or a typed answer; you can resubmit until it is graded) or to take a quiz (one attempt, scored instantly).

### 1.4 ERP admin

Sign in as `admin@campus.example.com`:
- **Examination schedule**: exam dates and planned lectures per course. Saving one updates Kairos's countdowns
  automatically.
- **Students**: a searchable directory showing the PRN, roll number and college email of every student.
- **Latest changes published** and **Connected apps**: the change feed Kairos reads, and whether the API and webhook are on.

---

## 2. Kairos landing page (`/`): awareness and consideration

| Feature | How to use it |
|---|---|
| **3D intelligence core** (hero) | Watch the animated model of your subjects. It pauses when off-screen. On devices without WebGL, or with *reduce motion* switched on, a static SVG replaces it. |
| **How it works** | A three-step explanation: your data, an explained estimate, a plan. |
| **Live model** | This runs the real trained model. Choose a preset (**Slipping**, **Steady**, **Strong**) or move the sliders. The predicted score, likely range, pass probability and risk update immediately. |
| **Features** / **Privacy** | What you get, and what is shared with faculty (nothing individual without your consent). |
| **Model card** (`/model`) | Held-out test metrics, the calibration chart, feature importance (SHAP), response curves and limitations. No login is needed. |
| **Theme toggle** (sun/moon icon) | Switches between the light *Paper* theme and the dark *Ink* theme. |

## 3. Create an account (`/register`): sign up from your college record

**Students** (college connected — the normal case):

1. Click **Get started** and keep **Student** selected.
2. Enter your **Full name (as in college records)**, your **College PRN** and a **Password** (the checklist shows which rules
   are met). *Optional:* a **Referral code** (`/register?ref=CODE` fills it in).
3. Tick the acknowledgement and click **Find my record**. If the name and PRN match a student in the college's records, the
   college emails a 6-digit code to your **college email** (shown masked). Someone who is not in the records cannot sign up.
4. Enter the code and click **Create my account**. Kairos creates your account **with your college email** (that's what you
   sign in with from now on), links your PRN and imports everything — class, subjects, attendance, marks, assignments and
   results — in the same step. *Demo:* the email is in the [development mailbox](http://localhost:8100/dev/mailbox).

Already have an account for that PRN? You'll see *"There is already a Kairos account for this PRN"* with a link to sign in.

**Faculty:** choose **Faculty**, enter name, email, password and the **Institution invite code** (`DIE-FACULTY-2026`), then
**Create account**. You link your staff ID afterwards (see §7).

**Try it:** sign up as **Rohan Patil**, PRN **`72241036H`** — he is in the college but not yet on Kairos.

## 4. Onboarding (`/onboarding`)

Because your records arrived with your account, onboarding is three short steps with **no data entry**:

| Step | What to do |
|---|---|
| **Your records** | Review what the college shared: class, roll number, PRN, last SGPA, and for each subject its attendance, internal marks and assignments. Set **Your target score per subject**, then click **Looks right — continue**. |
| **Preferences** | Weekly self-study time, study days, session length, email/WhatsApp-style alerts, and whether your faculty mentor may see your details. |
| **Review** | Click **Generate my prediction**, then **Show me** on the first-prediction reveal. |

Why the code? Knowing someone's name and PRN is not enough to read their records — only the person with access to that
college email can create the account. A PRN can belong to only one Kairos account.

Accounts created before the college was connected see a **College record** step first (name + PRN → code → import).
When no college system is connected at all, Kairos uses a five-step manual setup instead (class → subjects → per-subject
data → preferences → review).

## 5. Student workspace (`/app`): usage

Navigation: **Overview · Insight · Study plan · Academic data · Progress · Alerts · Reports · Profile**. On a phone:
**Overview · Insight · Study · Academic · More**.

### 5.1 Overview
1. **Overall prediction**: a credit-weighted score, likely range, pass probability, risk and change *vs previous*.
   **Recalculate** reruns the model now. Kairos also recalculates by itself whenever new college data changes something
   meaningfully.
2. **Needs attention first**: your highest-priority subject and why.
3. **Your next best actions** → **All actions →**.
4. **Subject performance**. 5. **Trajectory**. 6. **Today's plan** (with **Refresh it** if your priorities changed).
7. **Early warnings**. Plus **Countdown** to each exam and KPI tiles.

### 5.2 Insight: "Why this prediction?"
- **Prediction scope**: **Overall** or one subject.
- **01** Trajectory · **02** SHAP waterfall from a *Typical student* baseline (click a bar to read its explanation) ·
  **03 What if…** sliders with **Reset to my current data** (nothing is saved) · **04** Subject breakdown with
  *Why this subject is flagged* · **05** Next best actions (**How**, **Done**, **Dismiss**, 👍/👎).

### 5.3 Study plan
**Generate my plan** · tick a session to complete it (and rate topic confidence) · **…** → **Move to** / **Duration** /
**Remove task** · **Add task** · **Regenerate**. Completed sessions are logged as study time automatically, which is how
Kairos learns the one thing your college can't see: your self-study.

### 5.4 Academic data
- A blue bar shows **Linked to your college record · PRN … · synced n min ago**. Records also update automatically;
  **Sync now** pulls immediately.
- Subject cards open a **Details** sheet. Sections marked **FROM COLLEGE** are read-only: internal assessments, attendance
  (with week-by-week history), assignments, the prerequisite subject's mark and earlier semesters. If something is wrong,
  ask your teacher to correct it in the college system, and Kairos picks the change up by itself.
- **Yours to edit**: **Study time** (weekly estimate, or **Log today** for a real session) and **Topic confidence**. Topic
  confidence is pre-filled *from your scores* on each unit's graded assignments and quizzes until you set your own level.

### 5.5 Progress, Alerts, Reports, Profile
- **Progress**: history (**Compare subjects**), achievements, hours per week, plan follow-through, **Predicted vs actual**
  after each exam, and invite links (**Copy** / **Share**).
- **Alerts**: early warnings raised automatically, including those triggered by new college data. **Filter alerts**,
  **Mark as read** and **Mark all read**.
- **Reports**: weekly reports are created automatically. **Generate this week's** builds one now; **Print** / **Download PDF**.
- **Profile**: name, target, study preferences, notifications, privacy (*Share subject-level details with my faculty
  mentor*) and theme, then **Save changes**. The **College record** line shows your PRN and when it was linked and last
  synced.

## 6. The automation, end to end (2-minute demo)

1. Kairos: sign in as Rohan (`rohan.patil@student.example.com`, after signing him up in §3) and note his **Operating Systems** prediction.
2. College portal (http://localhost:8100): sign in as **Meera** → **Operating Systems · TE-COMP-A → Marks** → **New
   assessment** "Unit Test 3" → give Rohan **6** / 30 → **Save marks**. Or **Start today's lecture** → **Close lecture**
   without Rohan checking in.
3. Back in Kairos, refresh Rohan's pages. Within seconds the new mark is there, his OS prediction has dropped (about 49 → 40),
   OS is **high risk**, and **Alerts** shows *"Operating Systems is now high risk"*. Nobody typed anything into Kairos.
4. Admin → **College sync** shows the run: trigger *College webhook*, 1 change, 1 student updated, 1 prediction recalculated.

## 7. Faculty console (`/faculty`)

Sign in as `meera.deshpande@faculty.example.com`. **A new faculty account** sees *Link your staff record*: enter your
name and **Staff ID**, then the code from your college email. Your classes and courses then appear **automatically from the
college timetable** (mentor → whole class, subject teacher → that course) and stay in sync.

- **Filters**: Class, Subject, Risk filter, Trend period (4/8/12 weeks), **Class report** (PDF).
- **Class overview**: KPIs, risk distribution, attendance/assignment/internal-marks trends (all synced from the college),
  the anonymised scatter, and the lowest-scoring subjects.
- **Subjects**: weakest first, with averages and risk mix.
- **Students**: the attention list (sharp drops, low attendance, high risk) with search; **Details** requires the student's
  consent and is audit-logged; otherwise **Private**.

## 8. Admin console (`/admin`)

Sign in as `admin@kairos.example.com`.

- **Thresholds**: every risk, alert, recalculation and report rule, with validation. Click **Save (n)**.
- **Classes & access**: classes, exam dates and planned lectures come **from the college** (marked *Synced*). Faculty access
  marked *Timetable* follows the college timetable automatically. You can still **Grant access** manually for extra cases;
  manual grants can be removed.
- **Models**: registered model versions; **Activate** switches the serving model.
- **College sync**: connection, linked students and faculty, the change-feed position, last check, webhook and poll status,
  and an **audit trail** of every sync (what triggered it, the changes, students updated, predictions recalculated, errors).
  **Sync changes now** drains the feed immediately; **Full re-import** refreshes everyone.

## 9. Operator commands

| Command | Where | Purpose |
|---|---|---|
| `python -m campus.cli seed [--reset]` | `college/` | Load or rebuild the demo semester |
| `python -m campus.cli roster` | `college/` | List every student's class, roll number and PRN |
| `python -m app.cli seed --reset` | `backend/` | Rebuild Kairos's demo data (imports from the running college; refused in production) |
| `python -m app.cli college-sync [--full]` | `backend/` | Pull college changes now (normally automatic: webhooks + 60 s poll) |
| `python -m app.cli recalculate-all` | `backend/` | Refresh every prediction; schedule nightly |
| `python -m app.cli weekly-reports` | `backend/` | Generate due weekly reports; schedule weekly |
| `python -m app.cli export-training-data` | `backend/` | Export pseudonymised pre-exam features plus actual scores for retraining (with institutional approval) |
| `python -m app.cli export-schema` | `backend/` | Write the MySQL DDL to `database/schema.mysql.sql` |
| `python -m kairos_ml.training.train` | `ml/` | Retrain. The new version appears in **Admin → Models** |

## 10. Suggested 10-minute demo

1. Landing page → **Live model** → **Model card**.
2. **Get started** → sign up as **Rohan Patil / 72241036H** (code from the dev mailbox) → review imported records →
   **Generate my prediction** → **Show me**.
3. **Insight**: click a waterfall bar → **What if…** → mark an action **Done**. **Academic data**: note the read-only
   *From college* sections.
4. The automation demo from §6: the teacher records a mark or closes a lecture, and Kairos updates by itself with an alert.
5. Sign in as Priya → **Overview** (10 weeks of history imported from the college) → **Progress** → **Reports** → PDF.
6. Sign in as Meera → **Students** → search for Priya → **Details**.
7. Sign in as admin → **College sync** (audit trail) → **Classes & access** → **Thresholds**.
