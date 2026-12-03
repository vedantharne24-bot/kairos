"""Test configuration: isolated database, real trained model, fresh tables per test.

By default an SQLite file in a temp directory is used. Set TEST_DATABASE_URL (e.g. a MySQL 8 URL, as CI
does) to run the identical suite against another database.
"""

from __future__ import annotations

import os
import tempfile
from datetime import timedelta
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="kairos-test-"))
os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{(_TMP / 'test.db').as_posix()}",
    "JWT_SECRET": "test-secret-not-for-production-0123456789",
    "FACULTY_INVITE_CODE": "TEST-INVITE",
    "SEED_DEMO_PASSWORD": "Demo@12345",
    "LOG_LEVEL": "WARNING",
    # Stand-alone mode unless a test connects the college explicitly (see test_college_integration.py),
    # whatever the developer's backend/.env says.
    "COLLEGE_API_URL": "",
    "COLLEGE_API_KEY": "",
    "COLLEGE_WEBHOOK_SECRET": "",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.rate_limit import (  # noqa: E402
    college_link_limiter,
    college_sync_limiter,
    demo_limiter,
    login_limiter,
    register_limiter,
)
from app.core.time import local_today  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.ml.registry import registry  # noqa: E402
from app.models import (  # noqa: E402
    ClassSection,
    ClassSubject,
    FacultyClass,
    FacultyProfile,
    Institution,
    Subject,
    Topic,
    User,
)
from app.models.enums import FacultyRole, RoleName, SubjectCategory  # noqa: E402
from app.services import settings_service  # noqa: E402
from app.services.auth_service import create_user  # noqa: E402

PASSWORD = "Student@123"


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    for limiter in (login_limiter, register_limiter, demo_limiter, college_link_limiter, college_sync_limiter):
        limiter.reset()
    settings_service.clear_cache()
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
    with TestClient(app) as test_client:
        yield test_client
    # the lifespan loads the model registry against the fresh database
    assert registry.is_loaded


@pytest.fixture
def curriculum(db):
    """One institution, one class with three subjects (one elective) and topics."""
    institution = Institution(code="TST", name="Test Institute", city="Pune")
    db.add(institution)
    db.flush()
    cls = ClassSection(institution_id=institution.id, code="TE-A", name="Third Year A", program="B.Tech CE",
                       year_of_study=3, semester=5, academic_year="2026-27")
    other = ClassSection(institution_id=institution.id, code="TE-B", name="Third Year B", program="B.Tech CE",
                         year_of_study=3, semester=5, academic_year="2026-27")
    db.add_all([cls, other])
    subjects = []
    specs = [("OS", "Operating Systems", SubjectCategory.THEORY, True, False),
             ("TOC", "Theory of Computation", SubjectCategory.MATHEMATICAL, False, False),
             ("HCI", "Human-Computer Interaction", SubjectCategory.THEORY, False, True)]
    for code, name, category, has_lab, _ in specs:
        subject = Subject(code=code, name=name, category=category, credits=3, has_lab=has_lab, internal_max=30,
                          lab_max=25 if has_lab else None, lectures_per_week=3)
        subject.topics = [Topic(unit_no=i + 1, name=f"{code} Unit {i + 1}", weightage_pct=20, position=i) for i in range(5)]
        db.add(subject)
        subjects.append(subject)
    db.flush()
    today = local_today()
    for i, (subject, spec) in enumerate(zip(subjects, specs)):
        for section in (cls, other):
            db.add(ClassSubject(class_section_id=section.id, subject_id=subject.id, is_elective=spec[4],
                                exam_date=today + timedelta(days=30 + 3 * i), planned_lectures=40))
    db.commit()
    return {"class": cls, "other_class": other, "subjects": {s.code: s for s in subjects}}


def register(client, email: str, role: str = "student", **extra) -> dict:
    response = client.post("/api/v1/auth/register", json={
        "email": email, "password": PASSWORD, "full_name": "Test Person", "role": role, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def student_token(client, curriculum):
    data = register(client, "priya@example.com")
    return data["access_token"]


def make_faculty(db, curriculum, email="faculty@example.com", classes=("class",)) -> User:
    user = create_user(db, email=email, password=PASSWORD, full_name="Prof. Test", role=RoleName.FACULTY)
    profile = db.query(FacultyProfile).filter_by(user_id=user.id).one()
    for key in classes:
        db.add(FacultyClass(faculty_id=profile.id, class_section_id=curriculum[key].id, role=FacultyRole.MENTOR))
    db.commit()
    return user


def login(client, email: str) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def onboard_student(client, token: str, curriculum, roll="TA-01", attendance=(30, 36), internal=(21, 30),
                    assignments=(5, 6), hours=4.0, complete=True) -> None:
    """Drive the real onboarding API for one student."""
    h = auth_headers(token)
    today = local_today()
    r = client.post("/api/v1/students/me/class", json={"class_section_id": curriculum["class"].id, "roll_number": roll},
                    headers=h)
    assert r.status_code == 200, r.text
    r = client.put("/api/v1/students/me/previous-performance", json={"semester": 4, "sgpa": 7.8}, headers=h)
    assert r.status_code == 200, r.text
    for code in ("OS", "TOC"):
        sid = curriculum["subjects"][code].id
        for i, (obtained, maximum) in enumerate([internal, (internal[0] + 1, internal[1])]):
            r = client.post(f"/api/v1/academic-data/subjects/{sid}/assessments", headers=h, json={
                "component": "unit_test", "title": f"Unit Test {i + 1}", "marks_obtained": obtained,
                "max_marks": maximum, "assessed_on": (today - timedelta(days=20 - 10 * i)).isoformat()})
            assert r.status_code == 201, r.text
        r = client.post(f"/api/v1/academic-data/subjects/{sid}/attendance", headers=h,
                        json={"lectures_attended": attendance[0], "lectures_held": attendance[1]})
        assert r.status_code == 200, r.text
        r = client.post(f"/api/v1/academic-data/subjects/{sid}/assignments", headers=h,
                        json={"completed_assignments": assignments[0], "total_assignments": assignments[1]})
        assert r.status_code == 200, r.text
        r = client.patch(f"/api/v1/academic-data/subjects/{sid}", headers=h, json={"self_reported_weekly_hours": hours})
        assert r.status_code == 200, r.text
    if complete:
        r = client.post("/api/v1/students/me/onboarding/complete", headers=h)
        assert r.status_code == 200, r.text
