"""College ERP tests: isolated SQLite file, fresh tables per test, a tiny hand-built college."""

from __future__ import annotations

import os
import re
import tempfile
from datetime import timedelta
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="campus-test-"))
os.environ.update({
    "CAMPUS_ENVIRONMENT": "test",
    "CAMPUS_DATABASE_URL": f"sqlite:///{(_TMP / 'campus.db').as_posix()}",
    "CAMPUS_SECRET_KEY": "test-secret-key-not-for-production-0123456789",
    "CAMPUS_INTEGRATION_API_KEY": "test-api-key",
    "CAMPUS_KAIROS_WEBHOOK_URL": "",
    "CAMPUS_SEED_DEMO_PASSWORD": "Demo@12345",
    "CAMPUS_UPLOAD_DIR": (_TMP / "uploads").as_posix(),
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from campus.config import local_today  # noqa: E402
from campus.db import Base, SessionLocal, engine  # noqa: E402
from campus.main import app  # noqa: E402
from campus.models import ClassSection, Course, CourseUnit, Enrollment, Offering, Staff, Student, User  # noqa: E402
from campus.security import hash_password  # noqa: E402

PASSWORD = "Demo@12345"
API = {"X-API-Key": "test-api-key"}


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def world(db):
    """One class, one course (OS, with lab), one teacher and three students."""
    pw = hash_password(PASSWORD)
    teacher_user = User(email="teacher@college.test", password_hash=pw, full_name="Prof. Asha Verma", role="faculty")
    teacher = Staff(user=teacher_user, staff_id="T-100", department="Computer Engineering", designation="Professor")
    db.add(teacher)
    db.flush()
    cls = ClassSection(code="TE-X", name="Third Year X", program="B.Tech CE", year_of_study=3, semester=5,
                       academic_year="2026-27", mentor_id=teacher.id)
    course = Course(code="OS", name="Operating Systems", category="theory", credits=4, has_lab=True, lab_max=25,
                    lectures_per_week=4, prerequisite_code="COA")
    course.units = [CourseUnit(unit_no=i + 1, name=f"Unit {i + 1}", weightage_pct=20) for i in range(5)]
    db.add_all([cls, course])
    db.flush()
    offering = Offering(class_id=cls.id, course_id=course.id, teacher_id=teacher.id,
                        exam_date=local_today() + timedelta(days=30), planned_lectures=40)
    db.add(offering)
    db.flush()
    students = []
    for i, name in enumerate(["Kiran Rao", "Meghna Iyer", "Tanmay Shah"], start=1):
        user = User(email=f"s{i}@college.test", password_hash=pw, full_name=name, role="student")
        student = Student(user=user, prn=f"PRN00{i}", roll_no=f"X-{i:02d}", class_id=cls.id)
        db.add(student)
        db.flush()
        db.add(Enrollment(student_id=student.id, offering_id=offering.id))
        students.append(student)
    db.commit()
    return {"teacher": teacher, "class": cls, "course": course, "offering": offering, "students": students}


def csrf_from(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    assert match, "no CSRF token on the page"
    return match.group(1)


def login(client: TestClient, email: str) -> str:
    """Signs in through the portal form; returns a CSRF token for later posts."""
    token = csrf_from(client.get("/login").text)
    response = client.post("/login", data={"email": email, "password": PASSWORD, "csrf": token},
                           follow_redirects=False)
    assert response.status_code == 303, response.text
    return csrf_from(client.get(response.headers["location"]).text)
