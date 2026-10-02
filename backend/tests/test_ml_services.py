"""Unit tests for model serving, feature building, risk, alerts and recommendation logic."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.analytics.subject_analysis import overall_risk, subject_risk
from app.core.thresholds import Thresholds
from app.ml.feature_builder import _study_hours, previous_semester_pct
from app.ml.registry import registry
from app.models.enums import AlertSeverity, RiskLevel

TH = Thresholds.defaults()


def test_registry_loads_and_predicts(client):
    result = registry.predict([{"internal_pct": 70, "attendance_pct": 85, "assignment_completion_pct": 90,
                                "study_hours_per_week": 4, "previous_sem_pct": 68, "subject_category": "theory"}])
    row = result.iloc[0]
    assert 0 <= row.predicted_score <= 100 and 0 <= row.pass_probability <= 1


def test_public_demo_endpoint_runs_real_model(client):
    body = {"internal_pct": 55, "attendance_pct": 70, "assignment_completion_pct": 60, "study_hours_per_week": 2,
            "previous_sem_pct": 60, "subject_category": "mathematical"}
    response = client.post("/api/v1/ml/demo-predict", json=body)
    assert response.status_code == 200
    data = response.json()
    assert data["factors"] and data["base_value"] is not None
    better = client.post("/api/v1/ml/demo-predict", json={**body, "internal_pct": 85, "attendance_pct": 92}).json()
    assert better["predicted_score"] > data["predicted_score"]
    invalid = client.post("/api/v1/ml/demo-predict", json={**body, "attendance_pct": 140})
    assert invalid.status_code == 422


def test_model_card_exposes_metrics(client):
    card = client.get("/api/v1/ml/model-card").json()
    assert card["regression"]["test"]["mae"] > 0
    assert card["classification"]["test"]["roc_auc"] > 0.5
    assert card["explainability"]["global_importance"]
    assert card["dataset"]["synthetic"] is True
    assert "path" not in card["dataset"]


def test_health(client):
    assert client.get("/health").json()["model_loaded"] is True


@pytest.mark.parametrize("score,p,expected", [
    (80, 0.99, RiskLevel.LOW), (55, 0.95, RiskLevel.MEDIUM), (70, 0.85, RiskLevel.MEDIUM),
    (42, 0.95, RiskLevel.HIGH), (60, 0.6, RiskLevel.HIGH),
])
def test_subject_risk_thresholds(score, p, expected):
    assert subject_risk(score, p, TH) == expected


def test_overall_risk_rules():
    assert overall_risk([RiskLevel.LOW, RiskLevel.LOW], 0.95, 75, TH) == RiskLevel.LOW
    assert overall_risk([RiskLevel.LOW, RiskLevel.MEDIUM], 0.95, 70, TH) == RiskLevel.MEDIUM
    assert overall_risk([RiskLevel.HIGH, RiskLevel.HIGH], 0.9, 70, TH) == RiskLevel.HIGH
    assert overall_risk([RiskLevel.LOW], 0.3, 70, TH) == RiskLevel.HIGH


def test_study_hours_blends_new_log_with_estimate():
    today = date(2026, 10, 2)
    # Logging started today with one hour: the earlier 13 days fall back to the 4 h/week estimate.
    source, hours = _study_hours(today, [(today, 60)], 4.0, today)
    assert source == "log+estimate"
    assert 4.0 < hours < 4.5
    # Two full weeks of logs: purely measured.
    logs = [(today - timedelta(days=i), 30) for i in range(14)]
    source, hours = _study_hours(today - timedelta(days=20), logs, 4.0, today)
    assert source == "log" and hours == pytest.approx(3.5)
    assert _study_hours(None, [], None, today) == (None, None)
    assert _study_hours(None, [], 3.0, today) == ("estimate", 3.0)


def test_previous_semester_conversion():
    assert previous_semester_pct(SimpleNamespace(percentage=None, sgpa=8.1)) == pytest.approx(73.5)
    assert previous_semester_pct(SimpleNamespace(percentage=68.0, sgpa=7.0)) == 68.0
    assert previous_semester_pct(None) is None


def test_recommendation_engine_quantifies_actionable_changes(client):
    from app.ml.feature_builder import SubjectContext
    from app.recommendations.engine import SubjectOutcome, generate

    subject = SimpleNamespace(id=1, name="Operating Systems", credits=4)
    features = {"internal_pct": 48, "internal_trend": -8, "attendance_pct": 66, "assignment_completion_pct": 50,
                "study_hours_per_week": 1.5, "previous_sem_pct": 62, "prerequisite_pct": 55, "lab_pct": 60,
                "subject_category": "theory"}
    ctx = SubjectContext(student_subject=None, subject=subject, features=features, days_to_exam=18,
                         attendance=(24, 36), assignments=(3, 6), remaining_lectures=8)
    outcome = SubjectOutcome(ctx, score=44, pass_probability=0.6, risk=RiskLevel.HIGH, priority=70,
                             weak_topics=["Deadlocks"], rated_topic_count=3)
    student = SimpleNamespace(session_minutes=60, target_score=75, weekly_study_hours_available=14)
    drafts = generate(student, [outcome], registry.predict, TH, 3.0, set())
    types = {d.rec_type for d in drafts}
    assert len(drafts) == 4  # per-subject cap keeps the list focused
    assert {"increase_study", "complete_assignments"} <= types
    assert types <= {"increase_study", "complete_assignments", "improve_attendance", "revise_topics", "practice_pyq",
                     "consult_faculty"}
    study = next(d for d in drafts if d.rec_type == "increase_study")
    assert study.estimated_impact and study.estimated_impact > 0
    assert all(d.rationale and d.steps for d in drafts)
    assert drafts == sorted(drafts, key=lambda d: d.rank_score, reverse=True)
    # actions the model cannot quantify carry no invented impact number
    assert all(d.estimated_impact is None for d in drafts if d.rec_type in {"revise_topics", "practice_pyq",
                                                                          "consult_faculty"})
    # dismissed suggestions are not repeated
    again = generate(student, [outcome], registry.predict, TH, 3.0, {("increase_study", 1)})
    assert "increase_study" not in {d.rec_type for d in again}


def test_alert_dedupe_and_escalation(client, db, curriculum):
    from app.models import Alert, StudentProfile
    from app.services import alert_service
    from app.services.auth_service import create_user
    from app.models.enums import RoleName

    user = create_user(db, email="al@example.com", password="Student@123", full_name="Al", role=RoleName.STUDENT)
    db.commit()
    student = db.query(StudentProfile).filter_by(user_id=user.id).one()
    warn = alert_service.Candidate("low_attendance", AlertSeverity.WARNING, "t", "m", "low_attendance:1")
    assert len(alert_service.persist(db, student, [warn], TH)) == 1
    assert len(alert_service.persist(db, student, [warn], TH)) == 0  # within cooldown
    critical = alert_service.Candidate("low_attendance", AlertSeverity.CRITICAL, "t", "m", "low_attendance:1")
    assert len(alert_service.persist(db, student, [critical], TH)) == 1  # escalation allowed
    many = [alert_service.Candidate("x", AlertSeverity.INFO, "t", "m", f"k{i}") for i in range(20)]
    assert len(alert_service.persist(db, student, many, TH)) == TH.max_alerts_per_run
    db.commit()
    assert db.query(Alert).count() == 2 + int(TH.max_alerts_per_run)
