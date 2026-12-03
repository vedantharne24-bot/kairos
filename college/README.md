# DIE Campus — demo college ERP

A working stand-in for the systems a college already runs, so Kairos can be shown **without anyone typing marks,
attendance or assignments into it**. It is a separate application with its own database; Kairos only talks to it over
its HTTP integration API.

| Portal | Who | What it does |
|---|---|---|
| **Student Information System** (`/sis`) | Teachers | *Start today's lecture* shows a 6-character code + QR; students check themselves in; *Close lecture* marks everyone else absent automatically. Corrections by roster. Create assessments (unit test, mid-sem, lab, quiz…) and enter marks in a grid **or import a spreadsheet** (CSV `PRN,marks`, `AB` = absent). Mentor view of a whole class. |
| | Students | Attendance per course (with recent lectures), marks, semester results and earlier course results; *Check in to a lecture*. |
| **Assignment Portal** (`/lms`) | Teachers | Publish assignments (file/typed submission) or **multiple-choice quizzes that grade themselves**, tag them with a syllabus unit, see who submitted / is late / is missing, grade with feedback, download files. |
| | Students | To do / overdue / waiting for a grade / graded; submit online (PDF, Word, ZIP, code… up to 10 MB) or take the quiz once. |
| **ERP admin** (`/admin`) | Administrator | Examination schedule (exam dates, planned lectures), student directory with PRNs, recently published changes, integration status. |
| **Development mailbox** (`/dev/mailbox`) | Anyone (dev only) | Emails the ERP "sent" — e.g. the verification codes for linking Kairos accounts. |

## How Kairos connects

```
Kairos ──(X-API-Key)──► GET  /api/v1/catalog                      courses, units, classes, offerings, exam dates, teachers
                        POST /api/v1/identity/challenges          name + PRN/staff ID → 6-digit code to the college email
                        POST /api/v1/identity/challenges/{id}/verify
                        GET  /api/v1/students/{prn}               enrolment, lecture-by-lecture attendance, marks, results
                        GET  /api/v1/students/{prn}/coursework    assignments with release/due/submission times and scores
                        GET  /api/v1/staff/{staff_id}             mentorships and courses taught (→ Kairos access)
                        GET  /api/v1/roster                       every student (institution-wide provisioning)
                        GET  /api/v1/changes?after=<id>           append-only change feed
College ──(HMAC-signed webhook "changes.available")──► Kairos /api/v1/integrations/college/webhook
```

Every write that matters (closing a lecture, saving marks, a submission, a grade, a new assignment, an exam-date change)
appends a change event in the same transaction and wakes a background thread that sends **one** signed webhook (bursts
are coalesced). Kairos then pulls the feed from its cursor, re-imports exactly the affected students and recalculates
their predictions. If a webhook is lost, Kairos's periodic poll picks the change up.

Personal records are only served by PRN / staff ID, and a connected app only learns a person's ID after that person
proves it with the code emailed to their college address (rate-limited, 10-minute expiry, 5 attempts, single use).

## Run it

```bash
cd college
pip install -r requirements.txt          # installs the `campus` package (editable)
cp .env.example .env                     # set CAMPUS_SECRET_KEY; the API key / webhook secret must match backend/.env
python -m campus.cli seed                # demo semester (add --reset to rebuild)
uvicorn campus.main:app --reload --port 8100
```

Open http://localhost:8100 — demo accounts (all fictional, password `Kairos@2026`):

| Role | Email |
|---|---|
| Teacher (OS for TE-COMP-A/B, mentor of TE-COMP-A) | `meera.deshpande@faculty.example.com` |
| Student (the Kairos persona) | `priya.sharma@student.example.com` — PRN `72241021P` |
| Student **not yet on Kairos** | `rohan.patil@student.example.com` — PRN `72241036H` |
| ERP administrator | `admin@campus.example.com` |

`python -m campus.cli roster` prints every student's class, roll number and PRN. API reference: http://localhost:8100/api/docs.

## The demo semester

Ten weeks up to yesterday for 98 fictional students in three classes: lectures on each course's timetable (a few
cancelled), per-student attendance, two unit tests and two lab evaluations, two earlier semester results, earlier course
results (Kairos uses them as prerequisite marks), and six assignments per course (two auto-graded quizzes) with on-time,
late and missing submissions. Priya follows the persona's storyline (slipping in Operating Systems); today is left empty
so a teacher can run a live lecture.

## Security notes

Signed session cookies (`SameSite=Lax`, HTTPS-only in production), bcrypt passwords, a CSRF token on every form,
role separation between teacher/student/admin pages, teachers only manage the courses they teach, uploaded files are
stored under random names with an extension allow-list and size limit, the integration API requires an API key, and
webhooks are HMAC-SHA256 signed with a timestamp (Kairos rejects anything older than five minutes).

## Tests

```bash
cd college && python -m pytest     # 10 tests: live check-in + auto-absent, marks grid & CSV, quizzes, grading,
                                    # identity verification, change feed, CSRF, role separation, the demo seed
```
