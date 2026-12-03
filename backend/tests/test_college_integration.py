"""End-to-end tests of the college ERP integration.

The real college app (``campus``, in ``college/``) runs in-process with its own SQLite database, and
Kairos talks to it over its HTTP API exactly as in production. Skipped if the package isn't installed.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="campus-for-kairos-"))
for key, value in {
    "CAMPUS_ENVIRONMENT": "test",
    "CAMPUS_DATABASE_URL": f"sqlite:///{(_TMP / 'campus.db').as_posix()}",
    "CAMPUS_SECRET_KEY": "campus-test-secret-0123456789-abcdefghijklmnop",
    "CAMPUS_INTEGRATION_API_KEY": "test-api-key",
    "CAMPUS_KAIROS_WEBHOOK_URL": "",
    "CAMPUS_UPLOAD_DIR": (_TMP / "uploads").as_posix(),
}.items():
    os.environ.setdefault(key, value)

campus_main = pytest.importorskip("campus.main", reason="college ERP package not installed (pip install -e college)")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.integrations.college.client import CollegeClient, set_client_factory  # noqa: E402
from app.models import Alert, FacultyClass, StudentProfile  # noqa: E402
from campus import db as campus_db  # noqa: E402
from campus import models as cm  # noqa: E402
from campus.config import from_local, local_today  # noqa: E402
from campus.security import hash_password  # noqa: E402
from campus.services import attendance as campus_attendance  # noqa: E402

from .conftest import auth_headers, login, register  # noqa: E402

WEBHOOK_SECRET = "webhook-secret-for-tests"


def _build_college() -> None:
    """A small college: one class, two courses, two teachers, two students and some history."""
    campus_db.Base.metadata.drop_all(campus_db.engine)
    campus_db.Base.metadata.create_all(campus_db.engine)
    today = local_today()
    with campus_db.SessionLocal() as db:
        pw = hash_password("Campus@123")
        t1 = cm.Staff(user=cm.User(email="asha@college.example.com", password_hash=pw, full_name="Prof. Asha Verma", role="faculty"),
                      staff_id="T-100", department="Computer Engineering", designation="Professor")
        t2 = cm.Staff(user=cm.User(email="vinod@college.example.com", password_hash=pw, full_name="Dr. Vinod Rane", role="faculty"),
                      staff_id="T-200", department="Computer Engineering", designation="Professor")
        db.add_all([t1, t2])
        db.flush()
        cls = cm.ClassSection(code="TE-X", name="Third Year X", program="B.Tech CE", year_of_study=3, semester=5,
                              academic_year="2026-27", mentor_id=t1.id)
        os_course = cm.Course(code="OS", name="Operating Systems", category="theory", credits=4, has_lab=True,
                              lab_max=25, lectures_per_week=4, prerequisite_code="COA")
        os_course.units = [cm.CourseUnit(unit_no=i + 1, name=f"OS Unit {i + 1}", weightage_pct=20) for i in range(5)]
        toc = cm.Course(code="TOC", name="Theory of Computation", category="mathematical", credits=3, has_lab=False,
                        lectures_per_week=3, prerequisite_code="DM")
        toc.units = [cm.CourseUnit(unit_no=i + 1, name=f"TOC Unit {i + 1}", weightage_pct=20) for i in range(5)]
        db.add_all([cls, os_course, toc])
        db.flush()
        o_os = cm.Offering(class_id=cls.id, course_id=os_course.id, teacher_id=t1.id, planned_lectures=48,
                           exam_date=today + timedelta(days=40))
        o_toc = cm.Offering(class_id=cls.id, course_id=toc.id, teacher_id=t2.id, planned_lectures=36,
                            exam_date=today + timedelta(days=45))
        db.add_all([o_os, o_toc])
        db.flush()
        students = []
        for prn, name, email in (("PRN001", "Kiran Rao", "kiran@college.example.com"), ("PRN002", "Meghna Iyer", "meghna@college.example.com")):
            s = cm.Student(user=cm.User(email=email, password_hash=pw, full_name=name, role="student"), prn=prn,
                           roll_no=f"X-{prn[-2:]}", class_id=cls.id)
            db.add(s)
            db.flush()
            db.add_all([cm.Enrollment(student_id=s.id, offering_id=o_os.id), cm.Enrollment(student_id=s.id, offering_id=o_toc.id)])
            db.add(cm.SemesterResult(student_id=s.id, semester=4, sgpa=7.6, backlogs=0, declared_on=today - timedelta(days=90)))
            db.add_all([cm.CourseResult(student_id=s.id, course_code="COA", semester=3, percentage=64, grade="B+"),
                        cm.CourseResult(student_id=s.id, course_code="DM", semester=3, percentage=58, grade="B")])
            students.append(s)
        kiran = students[0]
        for offering, count, absent_at in ((o_os, 6, {2}), (o_toc, 4, {1})):
            for i in range(count):
                day = today - timedelta(days=20 - 3 * i)
                session = cm.LectureSession(offering_id=offering.id, held_on=day, started_at=from_local(datetime.combine(day, datetime.min.time())),
                                            closed_at=from_local(datetime.combine(day, datetime.min.time())) + timedelta(hours=1))
                db.add(session)
                db.flush()
                for s in students:
                    db.add(cm.AttendanceMark(session_id=session.id, student_id=s.id,
                                             present=not (s is kiran and i in absent_at), method="code"))
        ut_os = cm.Assessment(offering_id=o_os.id, kind="unit_test", title="Unit Test 1", max_marks=30, held_on=today - timedelta(days=10))
        ut_toc = cm.Assessment(offering_id=o_toc.id, kind="unit_test", title="Unit Test 1", max_marks=30, held_on=today - timedelta(days=9))
        db.add_all([ut_os, ut_toc])
        db.flush()
        db.add_all([cm.Mark(assessment_id=ut_os.id, student_id=kiran.id, marks=21),
                    cm.Mark(assessment_id=ut_toc.id, student_id=kiran.id, marks=18),
                    cm.Mark(assessment_id=ut_os.id, student_id=students[1].id, marks=None)])
        now = datetime.utcnow()
        a1 = cm.Assignment(offering_id=o_os.id, kind="submission", title="Assignment 1", unit_no=1, max_marks=10,
                           released_at=now - timedelta(days=10), due_at=now - timedelta(days=3))
        a2 = cm.Assignment(offering_id=o_os.id, kind="submission", title="Assignment 2", unit_no=2, max_marks=10,
                           released_at=now - timedelta(days=2), due_at=now + timedelta(days=5))
        db.add_all([a1, a2])
        db.flush()
        db.add(cm.Submission(assignment_id=a1.id, student_id=kiran.id, submitted_at=now - timedelta(days=5),
                             score=8, graded_at=now - timedelta(days=1), feedback="Good"))
        db.commit()


@pytest.fixture
def college(monkeypatch):
    _build_college()
    settings = get_settings()
    monkeypatch.setattr(settings, "college_api_url", "http://campus/api/v1")
    monkeypatch.setattr(settings, "college_api_key", "test-api-key")
    monkeypatch.setattr(settings, "college_webhook_secret", WEBHOOK_SECRET)
    http = TestClient(campus_main.app, base_url="http://campus")
    set_client_factory(lambda: CollegeClient("http://campus/api/v1", "test-api-key", http=http))
    yield
    set_client_factory(None)


def _existing_student(client, email: str) -> str:
    """A student account created before the college was connected (links afterwards). Returns a token."""
    from app.models.enums import RoleName
    from app.services.auth_service import create_user

    with SessionLocal() as db:
        create_user(db, email=email, password="Student@123", full_name="Test Person", role=RoleName.STUDENT)
        db.commit()
    return login(client, email)


def _last_code(to: str) -> str:
    with campus_db.SessionLocal() as db:
        email = db.scalar(select(cm.OutboxEmail).where(cm.OutboxEmail.to_address == to).order_by(cm.OutboxEmail.id.desc()))
    return re.search(r"\b(\d{6})\b", email.body).group(1)


def _link(client, token: str, identifier: str, name: str, college_email: str):
    h = auth_headers(token)
    started = client.post("/api/v1/college/link/start", headers=h, json={"identifier": identifier, "full_name": name})
    assert started.status_code == 201, started.text
    return client.post("/api/v1/college/link/verify", headers=h, json={
        "challenge_id": started.json()["challenge_id"], "code": _last_code(college_email)})


def _signed(body: bytes) -> dict[str, str]:
    ts = str(int(time.time()))
    sig = hmac.new(WEBHOOK_SECRET.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    return {"X-Campus-Timestamp": ts, "X-Campus-Signature": f"sha256={sig}", "Content-Type": "application/json"}


def test_link_by_prn_imports_everything_and_onboarding_completes(client, college):
    token = _existing_student(client, "kiran.personal@example.com")
    h = auth_headers(token)
    status = client.get("/api/v1/college/status", headers=h).json()
    assert status["enabled"] and not status["linked"]

    linked = _link(client, token, "prn001", "kiran rao", "kiran@college.example.com")
    assert linked.status_code == 200, linked.text
    imported = linked.json()["imported"]
    assert imported["subjects"] == 2 and imported["assessments"] == 2 and imported["semesters"] == 1
    assert imported["assignments"] == 2 and imported["submitted"] == 1

    profile = client.get("/api/v1/students/me/profile", headers=h).json()
    assert profile["college"]["linked"] and profile["college"]["prn"] == "PRN001"
    assert profile["class_section"]["code"] == "TE-X" and profile["roll_number"] == "X-01"
    assert profile["previous_performance"][0] == {**profile["previous_performance"][0], "sgpa": 7.6, "source": "college"}

    subjects = {s["subject"]["code"]: s for s in client.get("/api/v1/academic-data/subjects", headers=h).json()}
    os_data = subjects["OS"]
    assert os_data["source"] == "college"
    assert os_data["attendance"] == {"attended": 5, "held": 6}
    assert os_data["assignments"] == {"completed": 1, "total": 2}
    assert os_data["prerequisite_pct"] == 64 and subjects["TOC"]["prerequisite_pct"] == 58
    unit1 = next(t for t in os_data["topics"] if t["unit_no"] == 1)
    assert unit1["confidence"] == 4 and unit1["confidence_source"] == "college"  # 8/10 on unit 1 work

    done = client.post("/api/v1/students/me/onboarding/complete", headers=h)
    assert done.status_code == 200, done.text


def test_college_data_is_read_only_once_linked(client, college):
    token = _existing_student(client, "kiran.personal@example.com")
    h = auth_headers(token)
    assert _link(client, token, "PRN001", "Kiran Rao", "kiran@college.example.com").status_code == 200
    subject_id = client.get("/api/v1/academic-data/subjects", headers=h).json()[0]["subject"]["id"]
    blocked = client.post(f"/api/v1/academic-data/subjects/{subject_id}/attendance", headers=h,
                          json={"lectures_attended": 1, "lectures_held": 1})
    assert blocked.status_code == 409 and blocked.json()["error"]["details"]["managed_by"] == "college"
    assert client.put("/api/v1/students/me/previous-performance", headers=h,
                      json={"semester": 4, "sgpa": 9.9}).status_code == 409
    assert client.patch(f"/api/v1/academic-data/subjects/{subject_id}", headers=h,
                        json={"prerequisite_pct": 99}).status_code == 409
    # The student's own habits stay theirs.
    assert client.patch(f"/api/v1/academic-data/subjects/{subject_id}", headers=h,
                        json={"self_reported_weekly_hours": 4}).status_code == 200


def test_identity_checks(client, college):
    token = _existing_student(client, "someone@example.com")
    h = auth_headers(token)
    wrong_name = client.post("/api/v1/college/link/start", headers=h, json={"identifier": "PRN001", "full_name": "Not Kiran"})
    assert wrong_name.status_code == 404
    started = client.post("/api/v1/college/link/start", headers=h, json={"identifier": "PRN001", "full_name": "Kiran Rao"})
    code = _last_code("kiran@college.example.com")
    bad = "000000" if code != "000000" else "111111"
    assert client.post("/api/v1/college/link/verify", headers=h,
                       json={"challenge_id": started.json()["challenge_id"], "code": bad}).status_code == 400
    # Another account cannot complete a challenge it did not start.
    other = _existing_student(client, "other@example.com")
    stolen = client.post("/api/v1/college/link/verify", headers=auth_headers(other),
                         json={"challenge_id": started.json()["challenge_id"], "code": code})
    assert stolen.status_code == 404
    # A PRN can only belong to one Kairos account.
    assert _link(client, token, "PRN001", "Kiran Rao", "kiran@college.example.com").status_code == 200
    again = _link(client, other, "PRN001", "Kiran Rao", "kiran@college.example.com")
    assert again.status_code == 409


def test_teacher_closing_a_lecture_updates_kairos_automatically(client, college):
    token = _existing_student(client, "kiran.personal@example.com")
    h = auth_headers(token)
    assert _link(client, token, "PRN001", "Kiran Rao", "kiran@college.example.com").status_code == 200
    assert client.post("/api/v1/students/me/onboarding/complete", headers=h).status_code == 200

    # In the college: six OS lectures Kiran misses. Closing each marks the absentees automatically.
    with campus_db.SessionLocal() as cdb:
        offering = cdb.scalar(select(cm.Offering).join(cm.Course).where(cm.Course.code == "OS"))
        for _ in range(6):
            session = campus_attendance.start_session(cdb, offering)
            campus_attendance.close_session(cdb, session)

    body = json.dumps({"event": "changes.available", "last_id": 999}).encode()
    assert client.post("/api/v1/integrations/college/webhook", content=body,
                       headers={**_signed(body), "X-Campus-Signature": "sha256=forged"}).status_code == 401
    accepted = client.post("/api/v1/integrations/college/webhook", content=body, headers=_signed(body))
    assert accepted.status_code == 202  # the background task has already run under TestClient

    os_data = next(s for s in client.get("/api/v1/academic-data/subjects", headers=h).json() if s["subject"]["code"] == "OS")
    assert os_data["attendance"] == {"attended": 5, "held": 12}
    with SessionLocal() as db:
        student = db.scalar(select(StudentProfile).where(StudentProfile.prn == "PRN001"))
        titles = [a.title for a in db.scalars(select(Alert).where(Alert.student_id == student.id))]
    assert any("Operating Systems attendance" in t for t in titles), titles


def test_faculty_link_grants_access_and_admin_sees_integration(client, college, db):
    faculty = register(client, "asha.personal@example.com", role="faculty", invite_code="TEST-INVITE")["access_token"]
    linked = _link(client, faculty, "t-100", "Asha Verma", "asha@college.example.com")
    assert linked.status_code == 200, linked.text
    assert linked.json()["imported"]["assignments"] == 2  # mentor of TE-X + OS subject teacher
    classes = client.get("/api/v1/analytics/faculty/classes", headers=auth_headers(faculty)).json()
    assert [c["code"] for c in classes] == ["TE-X"]
    links = list(db.scalars(select(FacultyClass)))
    assert {link.source for link in links} == {"college"}

    from app.services.auth_service import create_user
    from app.models.enums import RoleName

    create_user(db, email="admin@example.com", password="Student@123", full_name="Admin", role=RoleName.ADMIN)
    db.commit()
    ah = auth_headers(login(client, "admin@example.com"))
    view = client.get("/api/v1/admin/integration", headers=ah).json()
    assert view["enabled"] and view["faculty_linked"] == 1 and any(r["trigger"] == "link" for r in view["runs"])
    class_subject_id = client.get("/api/v1/admin/classes", headers=ah).json()[0]["curriculum"][0]["id"]
    assert client.patch(f"/api/v1/admin/class-subjects/{class_subject_id}", headers=ah,
                        json={"planned_lectures": 10}).status_code == 409
    assert client.delete(f"/api/v1/admin/faculty-assignments/{links[0].id}", headers=ah).status_code == 409
    synced = client.post("/api/v1/admin/integration/sync", headers=ah, json={"mode": "full"})
    assert synced.status_code == 200 and synced.json()["result"]["error"] is None


# --- sign-up through the college (the normal way for new students) ------------------------------------------
def test_new_students_sign_up_with_their_prn_and_arrive_with_everything(client, college):
    blocked = client.post("/api/v1/auth/register", json={
        "email": "kiran.personal@example.com", "password": "Student@123", "full_name": "Kiran Rao", "role": "student"})
    assert blocked.status_code == 403 and blocked.json()["error"]["details"]["college_signup"] is True
    assert client.get("/api/v1/meta/college").json() == {"enabled": True, "institution": None}

    not_on_erp = client.post("/api/v1/auth/register/college/start", json={"prn": "NOPE999", "full_name": "Kiran Rao"})
    assert not_on_erp.status_code == 404  # only people in the college's records can sign up
    started = client.post("/api/v1/auth/register/college/start", json={"prn": "prn001", "full_name": "kiran rao"})
    assert started.status_code == 201, started.text
    challenge = started.json()["challenge_id"]
    weak = client.post("/api/v1/auth/register/college/verify",
                       json={"challenge_id": challenge, "code": _last_code("kiran@college.example.com"), "password": "password"})
    assert weak.status_code == 422  # rejected before the code is spent
    created = client.post("/api/v1/auth/register/college/verify", json={
        "challenge_id": challenge, "code": _last_code("kiran@college.example.com"), "password": "Student@123"})
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["user"]["email"] == "kiran@college.example.com" and body["user"]["full_name"] == "Kiran Rao"
    h = auth_headers(body["access_token"])

    profile = client.get("/api/v1/students/me/profile", headers=h).json()
    assert profile["college"]["linked"] and profile["college"]["prn"] == "PRN001"
    assert profile["class_section"]["code"] == "TE-X" and profile["onboarding_step"] >= 3
    subjects = {s["subject"]["code"]: s for s in client.get("/api/v1/academic-data/subjects", headers=h).json()}
    assert subjects["OS"]["attendance"] == {"attended": 5, "held": 6} and subjects["OS"]["source"] == "college"
    assert client.post("/api/v1/students/me/onboarding/complete", headers=h).status_code == 200
    assert login(client, "kiran@college.example.com")  # signs in with the college email from now on

    again = client.post("/api/v1/auth/register/college/start", json={"prn": "PRN001", "full_name": "Kiran Rao"})
    assert again.status_code == 409 and again.json()["error"]["details"]["sign_in"] is True

    # Faculty still register with the institution invite code (and link their staff ID afterwards).
    faculty = register(client, "asha.personal@example.com", role="faculty", invite_code="TEST-INVITE")
    assert faculty["user"]["role"] == "faculty"


def test_college_signup_is_unavailable_without_a_college(client):
    response = client.post("/api/v1/auth/register/college/start", json={"prn": "PRN001", "full_name": "Kiran Rao"})
    assert response.status_code == 422
    assert client.get("/api/v1/meta/college").json() == {"enabled": False, "institution": None}
