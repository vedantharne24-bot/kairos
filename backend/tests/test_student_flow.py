"""End-to-end student journey through the real API and the real model:

register -> join class -> enter academic data -> complete onboarding -> prediction with explanations
-> recommendations -> study plan -> complete a task -> data change triggers recalculation + alerts
-> what-if -> weekly report (+PDF) -> dashboard -> progress.
"""

from datetime import timedelta

from app.core.time import local_today
from tests.conftest import auth_headers, onboard_student

API = "/api/v1"


def test_full_student_journey(client, student_token, curriculum, db):
    h = auth_headers(student_token)
    # Before onboarding, academic endpoints explain what is missing.
    blocked = client.get(f"{API}/academic-data/subjects", headers=h)
    assert blocked.status_code == 422 and blocked.json()["error"]["details"]["onboarding_required"]

    onboard_student(client, student_token, curriculum, attendance=(25, 36), internal=(15, 30), assignments=(3, 6),
                    hours=1.5)

    # --- prediction -----------------------------------------------------------------------------
    latest = client.get(f"{API}/predictions/latest", headers=h)
    assert latest.status_code == 200, latest.text
    prediction = latest.json()
    assert 0 <= prediction["overall"]["interval_low"] <= prediction["overall"]["score"] <= prediction["overall"]["interval_high"] <= 100
    assert 0 <= prediction["overall"]["pass_probability"] <= 1
    assert prediction["overall"]["risk_level"] in {"low", "medium", "high"}
    assert prediction["trigger"] == "onboarding"
    assert len(prediction["subjects"]) == 2  # elective HCI not enrolled by default
    assert "estimate" in prediction["disclaimer"].lower()
    os_subject = next(s for s in prediction["subjects"] if s["subject"]["code"] == "OS")
    explanation = os_subject["explanation"]
    assert explanation is not None and explanation["factors"]
    # Shapley additivity: base value + contributions ~= predicted score (unclipped range here)
    total = explanation["base_value"] + sum(f["contribution"] for f in explanation["factors"])
    assert abs(total - os_subject["predicted_score"]) < 0.1
    flags = {f["code"] for f in os_subject["flags"]}
    assert {"low_attendance", "pending_assignments"} <= flags
    assert prediction["factors"] and prediction["summary"].startswith("Based on your current data")

    # --- recommendations: personalised, with model-estimated impact where quantifiable ----------
    recs = client.get(f"{API}/recommendations", headers=h).json()
    assert recs
    types = {r["rec_type"] for r in recs}
    assert "complete_assignments" in types
    assert any(r["estimated_impact"] and r["estimated_impact"] > 0 for r in recs)
    dismissed = client.patch(f"{API}/recommendations/{recs[0]['id']}", json={"status": "dismissed", "helpful": False},
                             headers=h)
    assert dismissed.status_code == 200 and dismissed.json()["status"] == "dismissed"

    # --- study plan -----------------------------------------------------------------------------
    plan = client.get(f"{API}/study-plans/current", headers=h).json()
    assert plan["tasks"] and plan["progress"]["completion_pct"] == 0
    assert sum(t["duration_minutes"] for t in plan["tasks"]) == plan["total_planned_minutes"]
    task = plan["tasks"][0]
    done = client.patch(f"{API}/study-plans/tasks/{task['id']}", json={"status": "completed", "confidence": 4}, headers=h)
    assert done.status_code == 200, done.text
    assert done.json()["task"]["status"] == "completed"
    assert done.json()["progress"]["minutes_completed"] == task["duration_minutes"]
    logs = client.get(f"{API}/academic-data/subjects/{task['subject_id']}/study-logs", headers=h).json()
    assert any(log["source"] == "plan_task" for log in logs)
    out_of_range = client.patch(f"{API}/study-plans/tasks/{task['id']}",
                                json={"scheduled_date": (local_today() + timedelta(days=30)).isoformat()}, headers=h)
    assert out_of_range.status_code == 422

    # --- meaningful change triggers automatic recalculation + early warnings --------------------
    os_id = curriculum["subjects"]["OS"].id
    small = client.post(f"{API}/academic-data/subjects/{os_id}/attendance", headers=h,
                        json={"lectures_attended": 25, "lectures_held": 36})
    assert small.json()["recalculation"]["triggered"] is False
    big = client.post(f"{API}/academic-data/subjects/{os_id}/attendance", headers=h,
                      json={"lectures_attended": 18, "lectures_held": 36})
    recalculation = big.json()["recalculation"]
    assert recalculation["triggered"] is True and recalculation["prediction_id"] != prediction["id"]
    alerts = client.get(f"{API}/alerts", headers=h).json()
    assert any(a["alert_type"] == "low_attendance" and a["severity"] == "critical" for a in alerts)
    assert all(a["message"] for a in alerts)
    count = client.get(f"{API}/alerts/count", headers=h).json()
    assert count["unread"] >= 1
    assert client.post(f"{API}/alerts/read-all", headers=h).status_code == 200
    assert client.get(f"{API}/alerts/count", headers=h).json()["unread"] == 0

    history = client.get(f"{API}/predictions/history", headers=h).json()
    assert len(history) >= 2

    # --- what-if simulation (nothing stored) ------------------------------------------------------
    before = len(client.get(f"{API}/predictions/history", headers=h).json())
    what_if = client.post(f"{API}/predictions/what-if", headers=h,
                          json={"subject_id": os_id, "study_hours_per_week": 8, "attendance_pct": 90})
    assert what_if.status_code == 200
    assert what_if.json()["delta"] > 0
    assert len(client.get(f"{API}/predictions/history", headers=h).json()) == before

    # --- weekly report + PDF --------------------------------------------------------------------
    report = client.post(f"{API}/reports/weekly/generate", headers=h)
    assert report.status_code == 201
    content = report.json()["content"]
    assert content["subjects"] and content["highlights"]
    pdf = client.get(f"{API}/reports/weekly/{report.json()['id']}/pdf", headers=h)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    # --- dashboard + progress -------------------------------------------------------------------
    dashboard = client.get(f"{API}/students/me/dashboard", headers=h).json()
    for key in ("prediction", "history", "recommendations", "plan", "alerts", "report", "upcoming_exams"):
        assert key in dashboard
    assert dashboard["prediction"]["id"] == history[-1]["id"]
    progress = client.get(f"{API}/students/me/progress", headers=h).json()
    assert progress["history"] and any(a["code"] == "first_forecast" for a in progress["achievements"])


def test_manual_recalculation_coalesces_rapid_runs(client, student_token, curriculum):
    h = auth_headers(student_token)
    onboard_student(client, student_token, curriculum)
    first = client.post(f"{API}/predictions", headers=h).json()
    second = client.post(f"{API}/predictions", headers=h).json()
    history = client.get(f"{API}/predictions/history", headers=h).json()
    ids = [p["id"] for p in history]
    assert second["id"] in ids and first["id"] not in ids  # superseded within the coalesce window


def test_validation_errors_are_friendly(client, student_token, curriculum):
    h = auth_headers(student_token)
    onboard_student(client, student_token, curriculum, complete=False)
    os_id = curriculum["subjects"]["OS"].id
    over = client.post(f"{API}/academic-data/subjects/{os_id}/attendance", headers=h,
                       json={"lectures_attended": 40, "lectures_held": 30})
    assert over.status_code == 422
    assert over.json()["error"]["code"] == "validation_error"
    future = client.post(f"{API}/academic-data/subjects/{os_id}/assessments", headers=h, json={
        "component": "unit_test", "title": "UT", "marks_obtained": 10, "max_marks": 30,
        "assessed_on": (local_today() + timedelta(days=3)).isoformat()})
    assert future.status_code == 422
    toc_id = curriculum["subjects"]["TOC"].id
    lab_without_lab = client.post(f"{API}/academic-data/subjects/{toc_id}/assessments", headers=h, json={
        "component": "lab", "title": "Lab", "marks_obtained": 10, "max_marks": 25,
        "assessed_on": local_today().isoformat()})
    assert lab_without_lab.status_code == 422


def test_cannot_touch_another_students_records(client, curriculum):
    from tests.conftest import register

    a = register(client, "a@example.com")["access_token"]
    b = register(client, "b@example.com")["access_token"]
    onboard_student(client, a, curriculum, roll="TA-01", complete=False)
    onboard_student(client, b, curriculum, roll="TA-02", complete=False)
    os_id = curriculum["subjects"]["OS"].id
    record_id = client.get(f"{API}/academic-data/subjects/{os_id}/assessments", headers=auth_headers(a)).json()[0]["id"]
    assert client.delete(f"{API}/academic-data/assessments/{record_id}", headers=auth_headers(b)).status_code == 404
    assert client.patch(f"{API}/academic-data/assessments/{record_id}", json={"marks_obtained": 1},
                        headers=auth_headers(b)).status_code == 404


def test_duplicate_roll_number_rejected(client, curriculum):
    from tests.conftest import register

    a = register(client, "x@example.com")["access_token"]
    b = register(client, "y@example.com")["access_token"]
    class_id = curriculum["class"].id
    assert client.post(f"{API}/students/me/class", json={"class_section_id": class_id, "roll_number": "TA-09"},
                       headers=auth_headers(a)).status_code == 200
    clash = client.post(f"{API}/students/me/class", json={"class_section_id": class_id, "roll_number": "ta-09"},
                        headers=auth_headers(b))
    assert clash.status_code == 409
