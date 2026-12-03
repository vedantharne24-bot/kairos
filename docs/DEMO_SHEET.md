# Demo sheet — IDs and passwords

All people and the institution are **fictional**. **Every password is `Kairos@2026`.**

## Open these

| App | URL |
|---|---|
| Kairos (the AI app) | http://localhost:5173 |
| College portals (Student Information System + Assignment Portal) | http://localhost:8100 |
| Development mailbox (verification codes) | http://localhost:8100/dev/mailbox |
| Kairos API docs | http://localhost:8000/docs |

Start everything with `./scripts/dev.ps1`. Reset the demo data (do this on demo day for fresh dates) with `./scripts/setup.ps1 -Reset`.

## Kairos logins

| Role | Email | Password | What to show |
|---|---|---|---|
| Student — Priya (persona) | `priya.sharma@student.example.com` | `Kairos@2026` | 10 weeks of history imported from the college; Operating Systems at high risk; Insight, plan, alerts, reports |
| Faculty — Prof. Meera Deshpande | `meera.deshpande@faculty.example.com` | `Kairos@2026` | Mentor of TE-COMP-A, OS teacher for TE-COMP-A/B — class analytics, attention list |
| Faculty — Prof. Rahul Joshi | `rahul.joshi@faculty.example.com` | `Kairos@2026` | Mentor of TE-COMP-B and SE-COMP-A |
| Admin | `admin@kairos.example.com` | `Kairos@2026` | Thresholds, Classes & access, Models, **College sync** |

## Live sign-up (student who is in the college but not yet on Kairos)

| Field | Value |
|---|---|
| Full name | `Rohan Patil` |
| College PRN | `72241036H` |
| Password (you choose) | `Kairos@2026` |
| Verification code | open http://localhost:8100/dev/mailbox and copy the 6-digit code |
| He then signs in as | `rohan.patil@student.example.com` |

To show the refusal: try PRN `99999999Z` with any name — "No college record matches that name and ID."
To show the duplicate check: try Priya (`Priya Sharma`, `72241021P`) — "There is already a Kairos account for this PRN."

Rohan can sign up only once. Reset (`./scripts/setup.ps1 -Reset`) to demo it again.

## College portal logins (http://localhost:8100)

| Role | Email | Password | What to show |
|---|---|---|---|
| Teacher — Prof. Meera Deshpande (OS) | `meera.deshpande@faculty.example.com` | `Kairos@2026` | Start lecture (code + QR), close lecture (auto-absent), marks grid / CSV import, assignments, quiz, grading |
| Student — Priya Sharma | `priya.sharma@student.example.com` | `Kairos@2026` | Attendance, marks, results, check in, submit assignment, take quiz |
| Student — Rohan Patil | `rohan.patil@student.example.com` | `Kairos@2026` | Same, for the student you signed up live |
| ERP administrator | `admin@campus.example.com` | `Kairos@2026` | Exam schedule, student directory with PRNs, change feed |

Other teachers (college portal only; they can register on Kairos as faculty with the invite code and link their staff ID):

| Staff ID | Name | Email | Teaches |
|---|---|---|---|
| `DIE-F-1042` | Prof. Meera Deshpande | `meera.deshpande@faculty.example.com` | OS (TE-A, TE-B), mentor TE-A |
| `DIE-F-1077` | Prof. Rahul Joshi | `rahul.joshi@faculty.example.com` | DSA (SE-A), mentor TE-B and SE-A |
| `DIE-F-1015` | Prof. Anjali Kulkarni | `anjali.kulkarni@faculty.example.com` | DBMS (TE-A, TE-B) |
| `DIE-F-1023` | Prof. Sameer Patwardhan | `sameer.patwardhan@faculty.example.com` | CN (TE-A, TE-B) |
| `DIE-F-1031` | Dr. Kavita Rao | `kavita.rao@faculty.example.com` | TOC (TE-A, TE-B), DM (SE-A) |
| `DIE-F-1056` | Dr. Nikhil Bhosale | `nikhil.bhosale@faculty.example.com` | ML (TE-A, TE-B), EM3 (SE-A) |
| `DIE-F-1064` | Prof. Sneha Gokhale | `sneha.gokhale@faculty.example.com` | HCI (TE-A, TE-B), OOP (SE-A) |
| `DIE-F-1089` | Prof. Vikram Sathe | `vikram.sathe@faculty.example.com` | COA (SE-A) |

Faculty invite code (Kairos faculty sign-up): `DIE-FACULTY-2026`

## A few more students (already on Kairos; same password in both systems)

| Class | Roll | PRN | Name | Email |
|---|---|---|---|---|
| TE-COMP-A | TA-01 | `72241001Z` | Aarav Gokhale | `aarav.gokhale.ta01@student.example.com` |
| TE-COMP-A | TA-02 | `72241002G` | Shreya Shinde | `shreya.shinde.ta02@student.example.com` |
| TE-COMP-B | TB-01 | `72242001G` | Varun Deshmukh | `varun.deshmukh.tb01@student.example.com` |
| SE-COMP-A | SA-01 | `72251001G` | Madhura Verma | `madhura.verma.sa01@student.example.com` |

Full list with PRNs: college admin → Students, or `python -m campus.cli roster` in `college/`.

## The 5-minute script

1. **Kairos** → Get started → sign up as **Rohan Patil / 72241036H** → code from the mailbox → his records appear → Looks right → Continue → **Generate my prediction**.
2. **College portal** → sign in as **Meera** → Operating Systems · TE-COMP-A → **Marks** → New assessment "Unit Test 3" → give Rohan **6**/30 → Save marks
   (or **Start today's lecture** → **Close lecture**).
3. **Kairos** (Rohan) → refresh → OS mark imported, OS prediction drops, **high risk alert** — nobody typed anything into Kairos.
4. **Kairos** → sign in as **admin** → **College sync** → the run triggered by the college webhook.
5. **Kairos** → sign in as **Meera** → Students → search Rohan / Priya → class analytics.
