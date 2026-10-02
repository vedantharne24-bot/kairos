"""Class-level analytics for faculty, computed from each student's latest prediction.

Privacy model:
* Faculty only see classes linked to them in ``faculty_classes``.
* Aggregates never expose individual data. The attention list shows the minimum needed to act
  (name, roll number, risk, weakest subject, reasons) — no contact details, study plans, alerts
  or self-ratings.
* Per-student drill-down requires the student's ``share_with_faculty`` consent and is written to
  the ``access_logs`` audit table.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from statistics import mean
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import NotFoundError, PermissionDeniedError
from app.core.thresholds import Thresholds
from app.core.time import utcnow
from app.models import (
    AccessLog,
    ClassSection,
    ClassSubject,
    FacultyClass,
    FacultyProfile,
    Prediction,
    StudentProfile,
    SubjectPrediction,
    User,
)
from app.models.enums import RiskLevel

RISK_ORDER = {RiskLevel.HIGH.value: 0, RiskLevel.MEDIUM.value: 1, RiskLevel.LOW.value: 2}


def _avg(values: list[float | None], digits: int = 1) -> float | None:
    present = [v for v in values if v is not None]
    return round(mean(present), digits) if present else None


def assigned_classes(db: Session, faculty: FacultyProfile) -> list[dict[str, Any]]:
    links = list(db.scalars(select(FacultyClass).where(FacultyClass.faculty_id == faculty.id)
                            .options(selectinload(FacultyClass.class_section), selectinload(FacultyClass.subject))))
    by_class: dict[int, dict[str, Any]] = {}
    for link in links:
        cls = link.class_section
        entry = by_class.setdefault(cls.id, {
            "id": cls.id, "code": cls.code, "name": cls.name, "program": cls.program, "semester": cls.semester,
            "academic_year": cls.academic_year, "roles": set(), "subjects": [],
        })
        entry["roles"].add(link.role.value)
        if link.subject is not None:
            entry["subjects"].append({"id": link.subject.id, "code": link.subject.code, "name": link.subject.name})
    counts = dict(db.execute(select(StudentProfile.class_section_id, func.count(StudentProfile.id))
                             .where(StudentProfile.class_section_id.in_(list(by_class) or [0]))
                             .group_by(StudentProfile.class_section_id)).all())
    result = []
    for entry in by_class.values():
        entry["roles"] = sorted(entry["roles"])
        entry["student_count"] = counts.get(entry["id"], 0)
        result.append(entry)
    return sorted(result, key=lambda e: e["code"])


def class_for_faculty(db: Session, faculty: FacultyProfile, class_id: int) -> ClassSection:
    linked = db.scalar(select(FacultyClass.id).where(FacultyClass.faculty_id == faculty.id,
                                                     FacultyClass.class_section_id == class_id).limit(1))
    if not linked:
        raise PermissionDeniedError("You are not assigned to this class.")
    cls = db.get(ClassSection, class_id)
    if cls is None:
        raise NotFoundError("Class not found.")
    return cls


def _latest_predictions(db: Session, class_id: int) -> list[tuple[StudentProfile, Prediction | None]]:
    ranked = (
        select(Prediction.id, func.row_number().over(partition_by=Prediction.student_id,
                                                     order_by=(Prediction.created_at.desc(), Prediction.id.desc())).label("rn"))
        .join(StudentProfile, StudentProfile.id == Prediction.student_id)
        .where(StudentProfile.class_section_id == class_id, Prediction.is_superseded.is_(False))
        .subquery()
    )
    latest_ids = select(ranked.c.id).where(ranked.c.rn == 1)
    predictions = {
        p.student_id: p for p in db.scalars(
            select(Prediction).where(Prediction.id.in_(latest_ids))
            .options(selectinload(Prediction.subjects).selectinload(SubjectPrediction.subject))
        )
    }
    students = list(db.scalars(select(StudentProfile).where(StudentProfile.class_section_id == class_id)
                               .options(selectinload(StudentProfile.user)).order_by(StudentProfile.roll_number)))
    return [(s, predictions.get(s.id)) for s in students]


def _subject_rows(prediction: Prediction, subject_id: int | None) -> list[SubjectPrediction]:
    return [sp for sp in prediction.subjects if subject_id is None or sp.subject_id == subject_id]


def _population(rows, subject_id: int | None, risk: RiskLevel | None):
    out = []
    for student, prediction in rows:
        if prediction is None:
            continue
        subjects = _subject_rows(prediction, subject_id)
        if not subjects:
            continue
        level = subjects[0].risk_level if subject_id else prediction.risk_level
        if risk is not None and level != risk:
            continue
        out.append((student, prediction, subjects, level))
    return out


def overview(db: Session, cls: ClassSection, subject_id: int | None = None, risk: RiskLevel | None = None) -> dict[str, Any]:
    rows = _latest_predictions(db, cls.id)
    population = _population(rows, subject_id, risk)
    distribution = {"low": 0, "medium": 0, "high": 0}
    scores, passes, attendance, assignments, internal, study = [], [], [], [], [], []
    for _, prediction, subjects, level in population:
        distribution[level.value] += 1
        scores.append(subjects[0].predicted_score if subject_id else prediction.overall_score)
        passes.append(subjects[0].pass_probability if subject_id else prediction.pass_probability)
        attendance.append(_avg([sp.features.get("attendance_pct") for sp in subjects]))
        assignments.append(_avg([sp.features.get("assignment_completion_pct") for sp in subjects]))
        internal.append(_avg([sp.features.get("internal_pct") for sp in subjects]))
        study.append(_avg([sp.features.get("study_hours_per_week") for sp in subjects]))
    last_updated = max((p.created_at for _, p, _, _ in population), default=None)
    return {
        "total_students": len(rows),
        "students_with_prediction": sum(1 for _, p in rows if p is not None),
        "students_in_view": len(population),
        "average_predicted_score": _avg(scores),
        "average_pass_probability": _avg(passes, 3),
        "average_attendance": _avg(attendance),
        "average_assignment_completion": _avg(assignments),
        "average_internal": _avg(internal),
        "average_study_hours": _avg(study),
        "risk_distribution": distribution,
        "last_updated": last_updated,
    }


def subjects(db: Session, cls: ClassSection, risk: RiskLevel | None = None) -> list[dict[str, Any]]:
    rows = _latest_predictions(db, cls.id)
    exam_dates = dict(db.execute(select(ClassSubject.subject_id, ClassSubject.exam_date)
                                 .where(ClassSubject.class_section_id == cls.id)).all())
    grouped: dict[int, list[SubjectPrediction]] = defaultdict(list)
    for _, prediction in rows:
        if prediction is None:
            continue
        for sp in prediction.subjects:
            if risk is None or sp.risk_level == risk:
                grouped[sp.subject_id].append(sp)
    result = []
    for subject_id, items in grouped.items():
        subject = items[0].subject
        distribution = {"low": 0, "medium": 0, "high": 0}
        for sp in items:
            distribution[sp.risk_level.value] += 1
        result.append({
            "subject_id": subject_id, "code": subject.code, "name": subject.name, "category": subject.category.value,
            "students": len(items),
            "average_predicted_score": _avg([sp.predicted_score for sp in items]),
            "average_pass_probability": _avg([sp.pass_probability for sp in items], 3),
            "average_attendance": _avg([sp.features.get("attendance_pct") for sp in items]),
            "average_internal": _avg([sp.features.get("internal_pct") for sp in items]),
            "average_assignment_completion": _avg([sp.features.get("assignment_completion_pct") for sp in items]),
            "average_study_hours": _avg([sp.features.get("study_hours_per_week") for sp in items]),
            "risk_distribution": distribution,
            "high_risk_share": round(distribution["high"] / len(items), 3),
            "exam_date": exam_dates.get(subject_id).isoformat() if exam_dates.get(subject_id) else None,
        })
    return sorted(result, key=lambda r: (r["average_predicted_score"] or 0))


def trends(db: Session, cls: ClassSection, weeks: int = 8, subject_id: int | None = None) -> list[dict[str, Any]]:
    now = utcnow()
    start = now - timedelta(weeks=weeks)
    history = list(db.scalars(
        select(Prediction).join(StudentProfile, StudentProfile.id == Prediction.student_id)
        .where(StudentProfile.class_section_id == cls.id, Prediction.is_superseded.is_(False),
               Prediction.created_at <= now)
        .options(selectinload(Prediction.subjects)).order_by(Prediction.created_at)
    ))
    points = []
    for w in range(weeks, -1, -1):
        cutoff = now - timedelta(weeks=w)
        latest: dict[int, Prediction] = {}
        for p in history:
            if p.created_at <= cutoff:
                latest[p.student_id] = p
        values, distribution = [], {"low": 0, "medium": 0, "high": 0}
        engagement: dict[str, list[float | None]] = {"attendance_pct": [], "assignment_completion_pct": [],
                                                      "internal_pct": [], "study_hours_per_week": []}
        for p in latest.values():
            if subject_id:
                sp = next((s for s in p.subjects if s.subject_id == subject_id), None)
                if sp is None:
                    continue
                values.append(sp.predicted_score)
                distribution[sp.risk_level.value] += 1
                for key in engagement:
                    engagement[key].append(sp.features.get(key))
            else:
                values.append(p.overall_score)
                distribution[p.risk_level.value] += 1
                for key in engagement:
                    engagement[key].append(_avg([s.features.get(key) for s in p.subjects]))
        if cutoff < start or not values:
            continue
        points.append({"week_ending": cutoff.date().isoformat(), "students": len(values),
                       "average_predicted_score": _avg(values),
                       "average_attendance": _avg(engagement["attendance_pct"]),
                       "average_assignment_completion": _avg(engagement["assignment_completion_pct"]),
                       "average_internal": _avg(engagement["internal_pct"]),
                       "average_study_hours": _avg(engagement["study_hours_per_week"]),
                       "risk_distribution": distribution})
    return points


def _attention_reasons(student, prediction, subjects, change_14d, th: Thresholds, subject_id) -> list[str]:
    reasons = []
    if subject_id is None and prediction.risk_level == RiskLevel.HIGH:
        reasons.append("Overall risk is high")
    high = [sp.subject.name for sp in subjects if sp.risk_level == RiskLevel.HIGH]
    if high:
        reasons.append(f"High risk in {', '.join(high[:3])}")
    if change_14d is not None and change_14d <= -th.attention_overall_drop:
        reasons.append(f"Prediction dropped {abs(change_14d):.1f} marks in 14 days")
    attendance = _avg([sp.features.get("attendance_pct") for sp in subjects])
    if attendance is not None and attendance < th.attention_attendance_pct:
        reasons.append(f"Average attendance {attendance:.0f}%")
    return reasons


def attention_list(
    db: Session, cls: ClassSection, th: Thresholds, subject_id: int | None = None, risk: RiskLevel | None = None,
    page: int = 1, page_size: int = 20, query: str | None = None,
) -> dict[str, Any]:
    rows = _latest_predictions(db, cls.id)
    if query:
        needle = query.strip().lower()
        rows = [(s, p) for s, p in rows
                if needle in s.user.full_name.lower() or needle in (s.roll_number or "").lower()]
    population = _population(rows, subject_id, risk)
    cutoff = utcnow() - timedelta(days=14)
    student_ids = [s.id for s, *_ in population]
    earlier: dict[int, Prediction] = {}
    for p in db.scalars(select(Prediction).where(Prediction.student_id.in_(student_ids or [0]),
                                                 Prediction.is_superseded.is_(False), Prediction.created_at <= cutoff)
                        .order_by(Prediction.created_at)):
        earlier[p.student_id] = p

    items = []
    for student, prediction, subjects, level in population:
        score = subjects[0].predicted_score if subject_id else prediction.overall_score
        before = earlier.get(student.id)
        change = None
        if before is not None:
            if subject_id:
                old = next((s for s in before.subjects if s.subject_id == subject_id), None)
                change = round(score - old.predicted_score, 1) if old else None
            else:
                change = round(score - before.overall_score, 1)
        reasons = _attention_reasons(student, prediction, subjects, change, th, subject_id)
        if not reasons:
            continue
        weakest = min(subjects, key=lambda sp: sp.predicted_score)
        items.append({
            "student_id": student.id, "name": student.user.full_name, "roll_number": student.roll_number,
            "predicted_score": score, "risk_level": level.value, "change_14d": change,
            "attendance_avg": _avg([sp.features.get("attendance_pct") for sp in subjects]),
            "weakest_subject": {"name": weakest.subject.name, "code": weakest.subject.code,
                                "predicted_score": weakest.predicted_score, "risk_level": weakest.risk_level.value},
            "reasons": reasons, "details_shared": student.share_with_faculty,
            "updated_at": prediction.created_at,
        })
    items.sort(key=lambda i: (RISK_ORDER[i["risk_level"]], i["predicted_score"]))
    total = len(items)
    start = (page - 1) * page_size
    return {"items": items[start:start + page_size], "total": total, "page": page, "page_size": page_size}


def distribution(db: Session, cls: ClassSection, subject_id: int | None = None) -> list[dict[str, Any]]:
    """Anonymised attendance-vs-prediction points (no identifiers) for the scatter chart."""
    points = []
    for _, prediction in _latest_predictions(db, cls.id):
        if prediction is None:
            continue
        for sp in _subject_rows(prediction, subject_id):
            attendance = sp.features.get("attendance_pct")
            if attendance is not None:
                points.append({"attendance": round(attendance, 1), "predicted_score": round(sp.predicted_score, 1),
                               "study_hours": sp.features.get("study_hours_per_week"), "risk_level": sp.risk_level.value})
    return points


def student_detail(db: Session, faculty: FacultyProfile, student_id: int, ip: str) -> dict[str, Any]:
    student = db.get(StudentProfile, student_id)
    if student is None or student.class_section_id is None:
        raise NotFoundError("Student not found.")
    class_for_faculty(db, faculty, student.class_section_id)
    if not student.share_with_faculty:
        raise PermissionDeniedError("This student has chosen not to share detailed data with faculty.")
    db.add(AccessLog(actor_user_id=faculty.user_id, student_id=student.id, action="view_student_detail", ip_address=ip[:45]))
    db.commit()
    history = list(db.scalars(select(Prediction).where(Prediction.student_id == student.id,
                                                       Prediction.is_superseded.is_(False))
                              .options(selectinload(Prediction.subjects)).order_by(Prediction.created_at)))
    latest = history[-1] if history else None
    user: User = student.user
    return {
        "student_id": student.id, "name": user.full_name, "roll_number": student.roll_number,
        "class_code": student.class_section.code if student.class_section else None,
        "latest": None if latest is None else {
            "created_at": latest.created_at, "overall_score": latest.overall_score, "risk_level": latest.risk_level.value,
            "pass_probability": latest.pass_probability,
            "subjects": [{"name": sp.subject.name, "code": sp.subject.code, "predicted_score": sp.predicted_score,
                          "risk_level": sp.risk_level.value, "attendance_pct": sp.features.get("attendance_pct"),
                          "internal_pct": sp.features.get("internal_pct"),
                          "assignment_completion_pct": sp.features.get("assignment_completion_pct"),
                          "flags": [{"label": f["label"], "detail": f["detail"]} for f in sp.flags]}
                         for sp in sorted(latest.subjects, key=lambda s: s.priority_rank)],
        },
        "history": [{"created_at": p.created_at, "overall_score": p.overall_score, "risk_level": p.risk_level.value}
                    for p in history[-12:]],
        "privacy_note": "Shown with the student's consent. This access has been recorded.",
    }


def class_report(db: Session, cls: ClassSection, th: Thresholds) -> dict[str, Any]:
    return {
        "class": {"id": cls.id, "code": cls.code, "name": cls.name, "semester": cls.semester,
                  "academic_year": cls.academic_year},
        "generated_at": utcnow().isoformat(),
        "overview": overview(db, cls),
        "subjects": subjects(db, cls),
        "trends": trends(db, cls, 8),
        "attention_count": attention_list(db, cls, th, page_size=1)["total"],
    }
