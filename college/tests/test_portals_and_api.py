from __future__ import annotations

import re
from datetime import timedelta

from sqlalchemy import select

from campus.config import local_today, utcnow
from campus.models import Assessment, Assignment, AttendanceMark, ChangeEvent, OutboxEmail, Submission
from campus.services import coursework

from .conftest import API, PASSWORD, login


def test_api_requires_key(client, world):
    assert client.get("/api/v1/catalog").status_code == 401
    assert client.get("/api/v1/catalog", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/api/v1/catalog", headers=API).status_code == 200


def test_catalog_lists_courses_classes_and_teachers(client, world):
    data = client.get("/api/v1/catalog", headers=API).json()
    assert data["institution"]["code"] == "DIE-PUNE"
    course = data["courses"][0]
    assert course["code"] == "OS" and course["prerequisite_code"] == "COA" and len(course["units"]) == 5
    cls = data["classes"][0]
    assert cls["code"] == "TE-X" and cls["mentor_staff_id"] == "T-100"
    assert cls["offerings"][0]["teacher_staff_id"] == "T-100" and cls["offerings"][0]["planned_lectures"] == 40


def test_identity_verification_by_emailed_code(client, world, db):
    bad = client.post("/api/v1/identity/challenges", headers=API,
                      json={"kind": "student", "identifier": "PRN001", "full_name": "Someone Else"})
    assert bad.status_code == 404
    started = client.post("/api/v1/identity/challenges", headers=API,
                          json={"kind": "student", "identifier": "prn001", "full_name": "kiran  rao"})
    assert started.status_code == 201, started.text
    body = started.json()
    assert body["sent_to"].endswith("@college.test") and "s1@" not in body["sent_to"]
    email = db.scalar(select(OutboxEmail).order_by(OutboxEmail.id.desc()))
    assert email.to_address == "s1@college.test"
    code = re.search(r"\b(\d{6})\b", email.body).group(1)
    url = f"/api/v1/identity/challenges/{body['challenge_id']}/verify"
    wrong = "000000" if code != "000000" else "111111"
    assert client.post(url, headers=API, json={"code": wrong}).status_code == 400
    ok = client.post(url, headers=API, json={"code": code})
    assert ok.status_code == 200 and ok.json() == {"kind": "student", "identifier": "PRN001", "full_name": "Kiran Rao"}
    assert client.post(url, headers=API, json={"code": code}).status_code == 410  # single use


def test_staff_identity_ignores_honorifics(client, world):
    started = client.post("/api/v1/identity/challenges", headers=API,
                          json={"kind": "staff", "identifier": "T-100", "full_name": "Asha Verma"})
    assert started.status_code == 201
    staff = client.get("/api/v1/staff/T-100", headers=API).json()
    assert staff["mentor_of"] == ["TE-X"] and staff["teaches"] == [{"class_code": "TE-X", "course_code": "OS"}]


def test_live_lecture_check_in_and_auto_absent(client, world, db):
    teacher_csrf = login(client, "teacher@college.test")
    offering = world["offering"]
    started = client.post(f"/sis/offerings/{offering.id}/sessions", data={"csrf": teacher_csrf, "topic": "Deadlocks"},
                          follow_redirects=False)
    session_url = started.headers["location"]
    page = client.get(session_url).text
    code = re.search(r'<div class="code" id="code">(\w+)</div>', page).group(1)
    assert "<svg" in page  # QR code for phones

    client.post("/logout", data={"csrf": teacher_csrf})
    student_csrf = login(client, "s1@college.test")
    wrong = client.post("/sis/checkin", data={"csrf": student_csrf, "code": "ZZZZZZ"})
    assert wrong.status_code == 400
    ok = client.post("/sis/checkin", data={"csrf": student_csrf, "code": code.lower()}, follow_redirects=False)
    assert ok.status_code == 303

    client.post("/logout", data={"csrf": student_csrf})
    teacher_csrf = login(client, "teacher@college.test")
    live = client.get(session_url + "/live.json").json()
    assert live["count"] == 1 and live["open"]
    closed = client.post(session_url + "/close", data={"csrf": teacher_csrf}, follow_redirects=False)
    assert closed.status_code == 303

    marks = {m.student_id: m for m in db.scalars(select(AttendanceMark))}
    first, second, _ = world["students"]
    assert marks[first.id].present and marks[first.id].method == "code"
    assert not marks[second.id].present and marks[second.id].method == "auto"
    record = client.get("/api/v1/students/PRN001", headers=API).json()
    assert record["courses"][0]["attendance"]["attended"] == 1 and record["courses"][0]["attendance"]["held"] == 1
    events = client.get("/api/v1/changes", headers=API).json()
    assert {e["prn"] for e in events["events"] if e["kind"] == "attendance"} == {"PRN001", "PRN002", "PRN003"}
    assert client.get(f"/api/v1/changes?after={events['last_id']}", headers=API).json()["events"] == []


def test_marks_grid_and_csv_import(client, world, db):
    csrf = login(client, "teacher@college.test")
    offering = world["offering"]
    created = client.post(f"/sis/offerings/{offering.id}/assessments", follow_redirects=False, data={
        "csrf": csrf, "kind": "unit_test", "title": "Unit Test 1", "max_marks": "30",
        "held_on": local_today().isoformat()})
    url = created.headers["location"]
    s1, s2, s3 = world["students"]
    saved = client.post(url + "/marks", data={"csrf": csrf, f"m_{s1.id}": "24.5", f"m_{s2.id}": "AB", f"m_{s3.id}": ""},
                        follow_redirects=False)
    assert saved.status_code == 303
    too_high = client.post(url + "/marks", data={"csrf": csrf, f"m_{s1.id}": "31"}, follow_redirects=True)
    assert "outside 0" in too_high.text, re.findall(r'<div class="flash[^>]*>[^<]*</div>', too_high.text)
    client.post(url + "/import", data={"csrf": csrf, "csv_text": "PRN,marks\nPRN003,18\nNOPE,10\n"})
    record = client.get("/api/v1/students/PRN003", headers=API).json()
    assert record["courses"][0]["assessments"][0]["marks"] == 18
    absent = client.get("/api/v1/students/PRN002", headers=API).json()["courses"][0]["assessments"][0]
    assert absent["marks"] is None
    assert db.scalar(select(Assessment)).title == "Unit Test 1"


def test_csrf_is_required(client, world):
    login(client, "teacher@college.test")
    response = client.post(f"/sis/offerings/{world['offering'].id}/sessions", data={"csrf": "forged"})
    assert response.status_code == 400


def test_role_separation(client, world):
    login(client, "s1@college.test")
    response = client.get(f"/sis/offerings/{world['offering'].id}")
    assert response.status_code == 403


def test_assignment_submission_quiz_and_grading(client, world, db):
    offering = world["offering"]
    s1, s2, _ = world["students"]
    quiz = coursework.create_assignment(
        db, offering, kind="quiz", title="Quiz 1", instructions="", unit_no=2, max_marks=10,
        due_at=utcnow() + timedelta(days=2), notify=False,
        questions=[coursework.QuestionIn("2+2?", ["3", "4"], 1), coursework.QuestionIn("Capital?", ["A", "B", "C"], 2)])
    late = coursework.create_assignment(
        db, offering, kind="submission", title="Assignment 1", instructions="Solve", unit_no=1, max_marks=10,
        due_at=utcnow() + timedelta(minutes=5), notify=False)
    late.released_at, late.due_at = utcnow() - timedelta(days=8), utcnow() - timedelta(days=1)
    db.commit()

    csrf = login(client, "s1@college.test")
    client.post(f"/lms/work/{quiz.id}/quiz", data={"csrf": csrf, "q0": "1", "q1": "0"})
    again = client.post(f"/lms/work/{quiz.id}/quiz", data={"csrf": csrf, "q0": "1", "q1": "2"}, follow_redirects=True)
    assert "already attempted" in again.text
    client.post(f"/lms/work/{late.id}/submit", data={"csrf": csrf, "text_answer": "My answer"},
                files={"upload": ("answer.pdf", b"%PDF-1.4 test", "application/pdf")})
    db.expire_all()
    quiz_sub = db.scalar(select(Submission).where(Submission.assignment_id == quiz.id))
    assert quiz_sub.score == 5 and quiz_sub.auto_graded
    work = db.scalar(select(Submission).where(Submission.assignment_id == late.id))
    assert work.is_late and work.stored_file and work.graded_at is None

    client.post("/logout", data={"csrf": csrf})
    csrf = login(client, "teacher@college.test")
    assert client.get(f"/lms/submissions/{work.id}/file").content.startswith(b"%PDF")
    client.post(f"/lms/assignments/{late.id}/grades", data={"csrf": csrf, f"score_{work.id}": "7.5",
                                                            f"feedback_{work.id}": "Good"})
    coursework_api = client.get("/api/v1/students/PRN001/coursework", headers=API).json()
    rows = {a["title"]: a for a in coursework_api["courses"][0]["assignments"]}
    assert rows["Quiz 1"]["score"] == 5 and rows["Assignment 1"]["late"] and rows["Assignment 1"]["score"] == 7.5
    pending = client.get("/api/v1/students/PRN002/coursework", headers=API).json()["courses"][0]["assignments"]
    assert all(a["submitted_at"] is None for a in pending)
    kinds = {e.kind for e in db.scalars(select(ChangeEvent))}
    assert "coursework" in kinds
    assert db.scalar(select(Assignment).where(Assignment.id == quiz.id)).questions[1].correct_index == 2


def test_demo_seed_builds_a_full_semester(db):
    from campus.seed import CampusSeeder

    summary = CampusSeeder(db).run()
    assert summary == {**summary, "students": 98, "classes": 3, "courses": 11, "staff": 8}
    from campus.api import student_record

    priya = student_record("72241021P", db)
    assert priya["full_name"] == "Priya Sharma" and priya["class"]["code"] == "TE-COMP-A"
    os_course = next(c for c in priya["courses"] if c["course_code"] == "OS")
    dbms = next(c for c in priya["courses"] if c["course_code"] == "DBMS")
    os_pct = os_course["attendance"]["attended"] / os_course["attendance"]["held"]
    assert os_pct < dbms["attendance"]["attended"] / dbms["attendance"]["held"]
    assert [a["marks"] for a in os_course["assessments"] if a["kind"] == "unit_test"] == [17.0, 13.0]
    assert {r["course_code"]: r["percentage"] for r in priya["course_results"]}["COA"] == 58.0
    assert PASSWORD  # seed accounts share the demo password
