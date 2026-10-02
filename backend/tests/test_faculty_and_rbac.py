from app.models import AccessLog, StudentProfile, User
from tests.conftest import auth_headers, login, make_faculty, onboard_student, register

API = "/api/v1"


def _class_with_students(client, curriculum):
    tokens = []
    profiles = [
        ("s1@example.com", "TA-01", dict(attendance=(20, 36), internal=(11, 30), assignments=(2, 6), hours=1.0)),
        ("s2@example.com", "TA-02", dict(attendance=(34, 36), internal=(26, 30), assignments=(6, 6), hours=5.0)),
        ("s3@example.com", "TA-03", dict(attendance=(29, 36), internal=(19, 30), assignments=(5, 6), hours=3.0)),
    ]
    for email, roll, kwargs in profiles:
        token = register(client, email)["access_token"]
        onboard_student(client, token, curriculum, roll=roll, **kwargs)
        tokens.append(token)
    return tokens


def test_role_based_access_control(client, db, curriculum):
    student = register(client, "stud@example.com")["access_token"]
    make_faculty(db, curriculum)
    faculty = login(client, "faculty@example.com")
    assert client.get(f"{API}/analytics/faculty/classes", headers=auth_headers(student)).status_code == 403
    assert client.get(f"{API}/students/me/profile", headers=auth_headers(faculty)).status_code == 403
    assert client.get(f"{API}/admin/settings", headers=auth_headers(student)).status_code == 403
    assert client.get(f"{API}/admin/settings", headers=auth_headers(faculty)).status_code == 403
    assert client.get(f"{API}/reports/class/{curriculum['class'].id}", headers=auth_headers(student)).status_code == 403


def test_faculty_analytics_are_computed_from_predictions(client, db, curriculum):
    _class_with_students(client, curriculum)
    make_faculty(db, curriculum)
    h = auth_headers(login(client, "faculty@example.com"))
    class_id = curriculum["class"].id

    classes = client.get(f"{API}/analytics/faculty/classes", headers=h).json()
    assert [c["id"] for c in classes] == [class_id] and classes[0]["student_count"] == 3

    overview = client.get(f"{API}/analytics/faculty/classes/{class_id}/overview", headers=h).json()
    assert overview["total_students"] == 3 and overview["students_with_prediction"] == 3
    assert sum(overview["risk_distribution"].values()) == 3
    assert 0 < overview["average_predicted_score"] < 100
    assert 50 < overview["average_attendance"] < 100

    os_id = curriculum["subjects"]["OS"].id
    filtered = client.get(f"{API}/analytics/faculty/classes/{class_id}/overview?subject_id={os_id}&risk=high",
                          headers=h).json()
    assert filtered["students_in_view"] <= 3

    subjects = client.get(f"{API}/analytics/faculty/classes/{class_id}/subjects", headers=h).json()
    assert {s["code"] for s in subjects} == {"OS", "TOC"}
    assert subjects == sorted(subjects, key=lambda s: s["average_predicted_score"])  # weakest first

    attention = client.get(f"{API}/analytics/faculty/classes/{class_id}/attention", headers=h).json()
    assert attention["total"] >= 1
    first = attention["items"][0]
    assert first["reasons"] and first["roll_number"] == "TA-01"
    assert "email" not in first and "phone" not in first  # minimal personal data

    found = client.get(f"{API}/analytics/faculty/classes/{class_id}/attention?q=ta-01", headers=h).json()
    assert [i["roll_number"] for i in found["items"]] == ["TA-01"]
    assert client.get(f"{API}/analytics/faculty/classes/{class_id}/attention?q=nobody", headers=h).json()["total"] == 0

    points = client.get(f"{API}/analytics/faculty/classes/{class_id}/distribution", headers=h).json()
    assert points and all(set(p) == {"attendance", "predicted_score", "study_hours", "risk_level"} for p in points)

    trends = client.get(f"{API}/analytics/faculty/classes/{class_id}/trends?weeks=4", headers=h).json()
    assert trends and trends[-1]["students"] == 3

    report = client.get(f"{API}/reports/class/{class_id}/pdf", headers=h)
    assert report.status_code == 200 and report.content.startswith(b"%PDF")


def test_faculty_cannot_view_unassigned_class(client, db, curriculum):
    make_faculty(db, curriculum)
    h = auth_headers(login(client, "faculty@example.com"))
    other = curriculum["other_class"].id
    assert client.get(f"{API}/analytics/faculty/classes/{other}/overview", headers=h).status_code == 403
    assert client.get(f"{API}/analytics/faculty/classes/{other}/attention", headers=h).status_code == 403


def test_student_drilldown_requires_consent_and_is_audited(client, db, curriculum):
    tokens = _class_with_students(client, curriculum)
    make_faculty(db, curriculum)
    h = auth_headers(login(client, "faculty@example.com"))
    student = db.query(StudentProfile).join(User).filter(User.email == "s1@example.com").one()

    detail = client.get(f"{API}/analytics/faculty/students/{student.id}", headers=h)
    assert detail.status_code == 200 and detail.json()["latest"]["subjects"]
    assert db.query(AccessLog).filter_by(student_id=student.id).count() == 1

    client.patch(f"{API}/students/me/profile", json={"share_with_faculty": False}, headers=auth_headers(tokens[0]))
    denied = client.get(f"{API}/analytics/faculty/students/{student.id}", headers=h)
    assert denied.status_code == 403


def test_admin_can_update_thresholds_with_validation(client, db, curriculum):
    from app.models.enums import RoleName
    from app.services.auth_service import create_user

    create_user(db, email="admin@example.com", password="Student@123", full_name="Admin", role=RoleName.ADMIN)
    db.commit()
    h = auth_headers(login(client, "admin@example.com"))
    settings = client.get(f"{API}/admin/settings", headers=h).json()
    assert any(s["key"] == "attendance_warning_pct" for s in settings)

    ok = client.put(f"{API}/admin/settings", json={"values": {"attendance_warning_pct": 80}}, headers=h)
    assert ok.status_code == 200
    assert next(s for s in ok.json() if s["key"] == "attendance_warning_pct")["value"] == 80

    out_of_range = client.put(f"{API}/admin/settings", json={"values": {"attendance_warning_pct": 5}}, headers=h)
    assert out_of_range.status_code == 422
    inconsistent = client.put(f"{API}/admin/settings", json={"values": {"attendance_critical_pct": 85}}, headers=h)
    assert inconsistent.status_code == 422
    unknown = client.put(f"{API}/admin/settings", json={"values": {"made_up": 1}}, headers=h)
    assert unknown.status_code == 422

    models = client.get(f"{API}/admin/models", headers=h).json()
    assert models and models[0]["is_active"]


def _admin_headers(client, db):
    from app.models.enums import RoleName
    from app.services.auth_service import create_user

    create_user(db, email="root@example.com", password="Student@123", full_name="Admin", role=RoleName.ADMIN)
    db.commit()
    return auth_headers(login(client, "root@example.com"))


def test_admin_grants_and_revokes_faculty_access(client, db, curriculum):
    # A self-registered faculty member starts with no classes...
    faculty = register(client, "newprof@example.com", role="faculty", invite_code="TEST-INVITE")["access_token"]
    assert client.get(f"{API}/analytics/faculty/classes", headers=auth_headers(faculty)).json() == []
    other = curriculum["other_class"].id
    assert client.get(f"{API}/analytics/faculty/classes/{other}/overview", headers=auth_headers(faculty)).status_code == 403

    h = _admin_headers(client, db)
    staff = client.get(f"{API}/admin/faculty", headers=h).json()
    prof = next(f for f in staff if f["email"] == "newprof@example.com")
    assert prof["assignments"] == []

    # ...until an administrator assigns a class (whole class = mentor).
    granted = client.post(f"{API}/admin/faculty-assignments", headers=h,
                          json={"faculty_id": prof["id"], "class_section_id": other})
    assert granted.status_code == 201 and granted.json()["role"] == "mentor"
    duplicate = client.post(f"{API}/admin/faculty-assignments", headers=h,
                            json={"faculty_id": prof["id"], "class_section_id": other})
    assert duplicate.status_code == 409
    assert client.get(f"{API}/analytics/faculty/classes/{other}/overview", headers=auth_headers(faculty)).status_code == 200

    # Subject-level assignments must reference the class curriculum.
    hci = curriculum["subjects"]["HCI"].id
    subject_level = client.post(f"{API}/admin/faculty-assignments", headers=h,
                                json={"faculty_id": prof["id"], "class_section_id": other, "subject_id": hci})
    assert subject_level.status_code == 201 and subject_level.json()["role"] == "subject_teacher"
    bad = client.post(f"{API}/admin/faculty-assignments", headers=h,
                      json={"faculty_id": prof["id"], "class_section_id": other, "subject_id": 9999})
    assert bad.status_code == 422

    removed = client.delete(f"{API}/admin/faculty-assignments/{granted.json()['id']}", headers=h)
    assert removed.status_code == 200
    client.delete(f"{API}/admin/faculty-assignments/{subject_level.json()['id']}", headers=h)
    assert client.get(f"{API}/analytics/faculty/classes/{other}/overview", headers=auth_headers(faculty)).status_code == 403

    # Students and faculty cannot use admin endpoints.
    assert client.get(f"{API}/admin/classes", headers=auth_headers(faculty)).status_code == 403


def test_admin_sets_exam_dates(client, db, curriculum):
    from datetime import timedelta

    from app.core.time import local_today

    token = register(client, "exam@example.com")["access_token"]
    onboard_student(client, token, curriculum)
    h = _admin_headers(client, db)
    classes = client.get(f"{API}/admin/classes", headers=h).json()
    te_a = next(c for c in classes if c["id"] == curriculum["class"].id)
    assert te_a["student_count"] == 1 and len(te_a["curriculum"]) == 3
    os_entry = next(e for e in te_a["curriculum"] if e["code"] == "OS")
    new_date = (local_today() + timedelta(days=9)).isoformat()
    updated = client.patch(f"{API}/admin/class-subjects/{os_entry['id']}", headers=h,
                           json={"exam_date": new_date, "planned_lectures": 44})
    assert updated.status_code == 200 and updated.json()["exam_date"] == new_date
    assert client.patch(f"{API}/admin/class-subjects/{os_entry['id']}", headers=h,
                        json={"planned_lectures": 0}).status_code == 422

    exams = client.get(f"{API}/students/me/dashboard", headers=auth_headers(token)).json()["upcoming_exams"]
    assert exams[0]["code"] == "OS" and exams[0]["days_left"] == 9


def test_faculty_trends_include_engagement(client, db, curriculum):
    _class_with_students(client, curriculum)
    make_faculty(db, curriculum)
    h = auth_headers(login(client, "faculty@example.com"))
    point = client.get(f"{API}/analytics/faculty/classes/{curriculum['class'].id}/trends?weeks=2", headers=h).json()[-1]
    for key in ("average_attendance", "average_assignment_completion", "average_internal", "average_study_hours"):
        assert point[key] is not None
