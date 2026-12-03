"""Maps college ERP records onto Kairos's academic tables.

Everything here is idempotent: re-importing the same payload changes nothing, so syncs can run as
often as needed. Rows created from the college carry ``source = "college"``; rows a student typed in
before linking keep ``source = "manual"`` and are left alone except where the college is authoritative
(class, enrolment, attendance, marks, coursework and results — for a linked student those are only
ever taken from the college).

The SIS sends lecture-by-lecture attendance and dated marks, and the Assignment Portal sends release and
submission times, so the cumulative snapshots written here are exact as of each date. That keeps
"as of" feature building (history replays, trends) correct.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError
from app.core.time import week_start
from app.models import (
    AcademicRecord,
    AssignmentRecord,
    AttendanceRecord,
    ClassSection,
    ClassSubject,
    Institution,
    PreviousPerformance,
    StudentProfile,
    StudentSubject,
    Subject,
    Topic,
    TopicRating,
)
from app.models.enums import AssessmentComponent, SubjectCategory

COLLEGE = "college"
COMPONENTS = {"unit_test": AssessmentComponent.UNIT_TEST, "mid_sem": AssessmentComponent.MID_SEM,
              "lab": AssessmentComponent.LAB, "quiz": AssessmentComponent.QUIZ, "other": AssessmentComponent.OTHER}


def local_date(iso: str | None) -> date | None:
    """College timestamps are UTC ISO strings; calendar dates use the institution time zone."""
    if not iso:
        return None
    moment = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(ZoneInfo(get_settings().timezone)).date()


def confidence_from_pct(pct: float) -> int:
    for cutoff, level in ((85, 5), (70, 4), (55, 3), (40, 2)):
        if pct >= cutoff:
            return level
    return 1


# --- catalog -------------------------------------------------------------------------------------------
def apply_catalog(db: Session, catalog: dict[str, Any]) -> dict[str, int]:
    inst_data = catalog["institution"]
    institution = db.scalar(select(Institution).where(Institution.code == inst_data["code"]))
    if institution is None:
        institution = Institution(code=inst_data["code"], name=inst_data["name"], city=inst_data.get("city", ""))
        db.add(institution)
        db.flush()
    else:
        institution.name, institution.city = inst_data["name"], inst_data.get("city", "")

    subjects = {s.code: s for s in db.scalars(select(Subject))}
    for course in catalog["courses"]:
        subject = subjects.get(course["code"])
        if subject is None:
            subject = Subject(code=course["code"])
            db.add(subject)
            subjects[subject.code] = subject
        subject.name, subject.category = course["name"], SubjectCategory(course["category"])
        subject.credits, subject.has_lab = course["credits"], course["has_lab"]
        subject.internal_max, subject.lab_max = course["internal_max"], course["lab_max"]
        subject.lectures_per_week, subject.description = course["lectures_per_week"], course.get("description", "")
        subject.prerequisite_code = course.get("prerequisite_code")
        db.flush()
        by_unit = {t.unit_no: t for t in subject.topics}
        for position, unit in enumerate(course["units"]):
            topic = by_unit.get(unit["unit_no"])
            if topic is None:
                subject.topics.append(Topic(unit_no=unit["unit_no"], name=unit["name"],
                                            weightage_pct=unit["weightage_pct"], position=position))
            else:
                topic.name, topic.weightage_pct, topic.position = unit["name"], unit["weightage_pct"], position
    db.flush()

    classes = 0
    for spec in catalog["classes"]:
        cls = db.scalar(select(ClassSection).where(ClassSection.institution_id == institution.id,
                                                   ClassSection.code == spec["code"],
                                                   ClassSection.academic_year == spec["academic_year"]))
        if cls is None:
            cls = ClassSection(institution_id=institution.id, code=spec["code"], academic_year=spec["academic_year"])
            db.add(cls)
        cls.name, cls.program = spec["name"], spec["program"]
        cls.year_of_study, cls.semester = spec["year_of_study"], spec["semester"]
        db.flush()
        existing = {cs.subject_id: cs for cs in db.scalars(select(ClassSubject).where(ClassSubject.class_section_id == cls.id))}
        for offering in spec["offerings"]:
            subject = subjects[offering["course_code"]]
            cs = existing.get(subject.id)
            if cs is None:
                cs = ClassSubject(class_section_id=cls.id, subject_id=subject.id)
                db.add(cs)
            cs.is_elective = offering["is_elective"]
            cs.exam_date = date.fromisoformat(offering["exam_date"]) if offering["exam_date"] else None
            cs.planned_lectures = offering["planned_lectures"]
        classes += 1
    db.flush()
    return {"subjects": len(catalog["courses"]), "classes": classes}


def class_for(db: Session, code: str, academic_year: str) -> ClassSection | None:
    return db.scalar(select(ClassSection).where(ClassSection.code == code, ClassSection.academic_year == academic_year))


# --- one student ---------------------------------------------------------------------------------------
@dataclass
class ImportSummary:
    subjects: int = 0
    assessments: int = 0
    attendance_snapshots: int = 0
    assignment_snapshots: int = 0
    assignments: int = 0
    submitted: int = 0
    semesters: int = 0
    topics_rated: int = 0
    missing_subjects: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


def _attendance_snapshots(sessions: list[dict[str, Any]], today: date) -> list[tuple[date, int, int]]:
    """Cumulative (attended, held) at the last lecture of every week, plus the latest lecture."""
    rows: list[tuple[date, int, int]] = []
    attended = held = 0
    ordered = sorted(sessions, key=lambda s: s["date"])
    for i, session in enumerate(ordered):
        day = date.fromisoformat(session["date"])
        if day > today:
            break
        held += 1
        attended += int(session["present"])
        nxt = date.fromisoformat(ordered[i + 1]["date"]) if i + 1 < len(ordered) else None
        if nxt is None or nxt > today or week_start(nxt) != week_start(day):
            rows.append((day, attended, held))
    return rows


def _assignment_snapshots(assignments: list[dict[str, Any]], today: date) -> list[tuple[date, int, int]]:
    """Cumulative (submitted, released) on every day something was released or submitted."""
    released: dict[date, int] = defaultdict(int)
    submitted: dict[date, int] = defaultdict(int)
    for a in assignments:
        r = local_date(a["released_at"])
        if r is None or r > today:
            continue
        released[r] += 1
        s = local_date(a["submitted_at"])
        if s is not None and s <= today:
            submitted[max(s, r)] += 1
    rows, total, done = [], 0, 0
    for day in sorted(set(released) | set(submitted)):
        total += released.get(day, 0)
        done += submitted.get(day, 0)
        rows.append((day, min(done, total), total))
    return rows


def apply_student(db: Session, student: StudentProfile, record: dict[str, Any], coursework: dict[str, Any],
                  today: date) -> ImportSummary:
    summary = ImportSummary()
    cls_data = record["class"]
    cls = class_for(db, cls_data["code"], cls_data["academic_year"])
    if cls is None:
        raise LookupError(f"Class {cls_data['code']} is not in the catalog yet")

    roll = record["roll_no"].strip().upper()
    holder = db.scalar(select(StudentProfile).where(StudentProfile.class_section_id == cls.id,
                                                    StudentProfile.roll_number == roll,
                                                    StudentProfile.id != student.id))
    if holder is not None:
        if holder.prn is not None:
            raise ConflictError("Another Kairos account is already linked to this roll number. Contact your administrator.")
        holder.roll_number = None  # the college record is authoritative; the unlinked claim is released
        db.flush()
    student.class_section_id, student.roll_number = cls.id, roll
    student.program, student.year_of_study, student.semester = cls.program, cls.year_of_study, cls.semester

    subjects = {s.code: s for s in db.scalars(select(Subject))}
    class_subjects = {cs.subject_id: cs for cs in db.scalars(select(ClassSubject).where(ClassSubject.class_section_id == cls.id))}
    enrolments = {e.subject_id: e for e in db.scalars(select(StudentSubject).where(StudentSubject.student_id == student.id))}
    earlier = {r["course_code"]: r["percentage"] for r in record.get("course_results", [])}
    work_by_course = {c["course_code"]: c["assignments"] for c in coursework.get("courses", [])}
    ratings = {r.topic_id: r for r in db.scalars(select(TopicRating).where(TopicRating.student_id == student.id))}

    enrolled_ids: set[int] = set()
    for course in record["courses"]:
        subject = subjects.get(course["course_code"])
        if subject is None:
            summary.missing_subjects.append(course["course_code"])
            continue
        cs = class_subjects.get(subject.id)
        e = enrolments.get(subject.id)
        if e is None:
            e = StudentSubject(student_id=student.id, subject_id=subject.id)
            db.add(e)
            enrolments[subject.id] = e
        e.class_subject_id = cs.id if cs else None
        e.is_active, e.source = True, COLLEGE
        e.prerequisite_pct = earlier.get(subject.prerequisite_code) if subject.prerequisite_code else None
        db.flush()
        enrolled_ids.add(subject.id)
        summary.subjects += 1

        # Attendance: rebuild the college-sourced snapshots from lecture-level data.
        db.execute(delete(AttendanceRecord).where(AttendanceRecord.student_subject_id == e.id,
                                                  AttendanceRecord.source == COLLEGE))
        for day, attended, held in _attendance_snapshots(course["attendance"]["sessions"], today):
            db.add(AttendanceRecord(student_subject_id=e.id, lectures_attended=attended, lectures_held=held,
                                    recorded_on=day, source=COLLEGE))
            summary.attendance_snapshots += 1

        # Marks: upsert by the college's assessment id; absent (no marks) is left out.
        existing = {r.external_ref: r for r in db.scalars(select(AcademicRecord).where(
            AcademicRecord.student_subject_id == e.id, AcademicRecord.source == COLLEGE))}
        seen: set[str] = set()
        for a in course["assessments"]:
            component = COMPONENTS.get(a["kind"], AssessmentComponent.OTHER)
            held_on = date.fromisoformat(a["held_on"])
            if a["marks"] is None or held_on > today or (component == AssessmentComponent.LAB and not subject.has_lab):
                continue
            ref = f"sis:{a['id']}"
            seen.add(ref)
            row = existing.get(ref)
            if row is None:
                row = AcademicRecord(student_subject_id=e.id, source=COLLEGE, external_ref=ref)
                db.add(row)
            row.component, row.title = component, a["title"][:80]
            row.marks_obtained, row.max_marks, row.assessed_on = float(a["marks"]), float(a["max_marks"]), held_on
            summary.assessments += 1
        for ref, row in existing.items():
            if ref not in seen:
                db.delete(row)

        # Coursework: completion snapshots + topic mastery from graded work.
        work = work_by_course.get(course["course_code"], [])
        db.execute(delete(AssignmentRecord).where(AssignmentRecord.student_subject_id == e.id,
                                                  AssignmentRecord.source == COLLEGE))
        for day, done, total in _assignment_snapshots(work, today):
            db.add(AssignmentRecord(student_subject_id=e.id, completed_assignments=done, total_assignments=total,
                                    recorded_on=day, source=COLLEGE))
            summary.assignment_snapshots += 1
        summary.assignments += sum(1 for a in work if (local_date(a["released_at"]) or today) <= today)
        summary.submitted += sum(1 for a in work if a["submitted_at"])
        unit_scores: dict[int, list[float]] = defaultdict(list)
        for a in work:
            if a["unit_no"] and a["score"] is not None and a["graded_at"]:
                unit_scores[a["unit_no"]].append(a["score"] / a["max_marks"] * 100)
        for topic in subject.topics:
            scores = unit_scores.get(topic.unit_no)
            if not scores:
                continue
            level = confidence_from_pct(sum(scores) / len(scores))
            rating = ratings.get(topic.id)
            if rating is None:
                rating = TopicRating(student_id=student.id, topic_id=topic.id, confidence=level, source=COLLEGE)
                db.add(rating)
                ratings[topic.id] = rating
                summary.topics_rated += 1
            elif rating.source == COLLEGE and rating.confidence != level:
                rating.confidence = level
                summary.topics_rated += 1

    for subject_id, e in enrolments.items():
        if subject_id not in enrolled_ids and e.is_active:
            e.is_active = False  # dropped at the college (enrolment is the college's decision once linked)

    # Results of earlier semesters.
    previous = {p.semester: p for p in db.scalars(select(PreviousPerformance).where(PreviousPerformance.student_id == student.id))}
    semesters = set()
    for result in record.get("semester_results", []):
        if result["semester"] >= cls.semester:
            continue
        p = previous.get(result["semester"])
        if p is None:
            p = PreviousPerformance(student_id=student.id, semester=result["semester"])
            db.add(p)
        p.sgpa, p.percentage, p.backlogs, p.source = result["sgpa"], None, result["backlogs"], COLLEGE
        semesters.add(result["semester"])
        summary.semesters += 1
    for semester, p in previous.items():
        if semester not in semesters and p.source == COLLEGE:
            db.delete(p)
    db.flush()
    return summary
