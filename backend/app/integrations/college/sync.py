"""Linking accounts to college records and keeping them in sync.

How data arrives without anyone typing it:

1. A student links once: name + PRN -> a one-time code goes to their college email -> they enter it.
   Kairos then imports everything (class, subjects, lecture attendance, marks, assignments, results).
2. Afterwards the college publishes an append-only change feed. Kairos reads it
   - when the college's signed webhook says "changes available" (near-instant), and
   - every ``COLLEGE_SYNC_INTERVAL_SECONDS`` as a safety net (a lost webhook only delays an update).
3. Each changed student is re-imported and, if the change is meaningful, their prediction is
   recalculated automatically — which raises early-warning alerts exactly as a manual edit would.

Faculty link with their staff ID the same way; their class/subject access then follows the college
timetable (mentorships and courses taught) automatically.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainValidationError
from app.core.time import local_today, utcnow
from app.integrations.college import importer
from app.integrations.college.client import CollegeClient, CollegeError, get_client
from app.models import (
    AcademicRecord,
    AssignmentRecord,
    AttendanceRecord,
    ClassSection,
    FacultyClass,
    FacultyProfile,
    IntegrationState,
    StudentProfile,
    StudentSubject,
    Subject,
    SyncRun,
)
from app.models.enums import FacultyRole
from app.services.prediction_service import maybe_recalculate

log = logging.getLogger("kairos.college")

LEASE_KEY = "college.sync"
CURSOR_KEY = "college.cursor"
LAST_CHECK_KEY = "college.last_check"
LEASE_SECONDS = 300
MAX_PAGES_PER_RUN = 20


# --- small key/value state + lease -----------------------------------------------------------------
def get_state(db: Session, key: str) -> str | None:
    row = db.get(IntegrationState, key)
    return row.value if row else None


def set_state(db: Session, key: str, value: str) -> None:
    row = db.get(IntegrationState, key)
    if row is None:
        db.add(IntegrationState(key=key, value=value))
    else:
        row.value = value


def acquire_lease(db: Session, seconds: int = LEASE_SECONDS) -> bool:
    """Cross-worker lock so only one process works through the change feed at a time."""
    now = utcnow()
    if db.get(IntegrationState, LEASE_KEY) is None:
        db.add(IntegrationState(key=LEASE_KEY, lease_until=now + timedelta(seconds=seconds)))
        try:
            db.commit()
            return True
        except IntegrityError:
            db.rollback()
            return False
    result = db.execute(update(IntegrationState)
                        .where(IntegrationState.key == LEASE_KEY,
                               or_(IntegrationState.lease_until.is_(None), IntegrationState.lease_until < now))
                        .values(lease_until=now + timedelta(seconds=seconds)))
    db.commit()
    return result.rowcount == 1


def release_lease(db: Session) -> None:
    db.execute(update(IntegrationState).where(IntegrationState.key == LEASE_KEY).values(lease_until=None))
    db.commit()


# --- catalog ---------------------------------------------------------------------------------------
def sync_catalog(db: Session, client: CollegeClient | None = None) -> dict[str, int]:
    counts = importer.apply_catalog(db, (client or get_client()).catalog())
    db.commit()
    return counts


# --- students --------------------------------------------------------------------------------------
@dataclass
class StudentSync:
    summary: importer.ImportSummary
    recalculated: bool = False
    changes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {**self.summary.as_dict(), "recalculated": self.recalculated, "changes": self.changes}


def sync_student(db: Session, student: StudentProfile, client: CollegeClient | None = None, *,
                 recalc: bool = True, today: date | None = None) -> StudentSync:
    if student.prn is None:
        raise DomainValidationError("Link your college account first.")
    client = client or get_client()
    record, coursework = client.student(student.prn), client.coursework(student.prn)
    try:
        summary = importer.apply_student(db, student, record, coursework, today or local_today())
    except LookupError:
        importer.apply_catalog(db, client.catalog())  # a new class/course appeared: refresh the catalog first
        summary = importer.apply_student(db, student, record, coursework, today or local_today())
    student.college_synced_at = utcnow()
    db.commit()
    result = StudentSync(summary)
    if recalc:
        outcome = maybe_recalculate(db, student)
        result.recalculated, result.changes = outcome.triggered, list(outcome.changes or [])
    return result


def _clear_manual_records(db: Session, student: StudentProfile) -> None:
    """Once linked, the college is the source of truth for marks, attendance and coursework."""
    ids = select(StudentSubject.id).where(StudentSubject.student_id == student.id)
    for model in (AcademicRecord, AttendanceRecord, AssignmentRecord):
        db.execute(delete(model).where(model.student_subject_id.in_(ids), model.source != importer.COLLEGE))


def link_student(db: Session, student: StudentProfile, prn: str, client: CollegeClient | None = None) -> StudentSync:
    prn = prn.strip().upper()
    holder = db.scalar(select(StudentProfile.id).where(StudentProfile.prn == prn, StudentProfile.id != student.id))
    if holder is not None:
        raise ConflictError("This PRN is already linked to another Kairos account. Contact your administrator.")
    client = client or get_client()
    if not db.scalar(select(ClassSection.id).limit(1)) or not db.scalar(select(Subject.prerequisite_code).limit(1)):
        sync_catalog(db, client)
    student.prn, student.college_linked_at = prn, utcnow()
    _clear_manual_records(db, student)
    db.flush()
    result = sync_student(db, student, client, recalc=student.onboarding_completed_at is not None)
    student.onboarding_step = max(student.onboarding_step, 3)
    db.commit()
    _record(db, "student", "link", events=0, students=1, recalculated=int(result.recalculated),
            message=f"Linked PRN {prn}")
    return result


# --- faculty -----------------------------------------------------------------------------------------
def sync_faculty(db: Session, faculty: FacultyProfile, client: CollegeClient | None = None) -> int:
    """Class/subject access follows the college timetable. Manually granted access is left alone."""
    if not faculty.employee_code:
        return 0
    record = (client or get_client()).staff(faculty.employee_code)
    classes = {c.code: c for c in db.scalars(select(ClassSection))}
    subjects = {s.code: s for s in db.scalars(select(Subject))}
    wanted: set[tuple[int, int | None, FacultyRole]] = set()
    for code in record["mentor_of"]:
        if code in classes:
            wanted.add((classes[code].id, None, FacultyRole.MENTOR))
    for t in record["teaches"]:
        if t["class_code"] in classes and t["course_code"] in subjects:
            wanted.add((classes[t["class_code"]].id, subjects[t["course_code"]].id, FacultyRole.SUBJECT_TEACHER))
    existing = {(a.class_section_id, a.subject_id): a for a in faculty.assignments}
    for class_id, subject_id, role in wanted:
        row = existing.get((class_id, subject_id))
        if row is None:
            faculty.assignments.append(FacultyClass(class_section_id=class_id, subject_id=subject_id, role=role,
                                                    source=importer.COLLEGE))
    keep = {(c, s) for c, s, _ in wanted}
    for key, row in existing.items():
        if row.source == importer.COLLEGE and key not in keep:
            db.delete(row)
    faculty.department = record.get("department") or faculty.department
    faculty.designation = record.get("designation") or faculty.designation
    db.commit()
    return len(wanted)


def link_faculty(db: Session, faculty: FacultyProfile, staff_id: str, client: CollegeClient | None = None) -> int:
    staff_id = staff_id.strip().upper()
    holder = db.scalar(select(FacultyProfile.id).where(FacultyProfile.employee_code == staff_id,
                                                       FacultyProfile.id != faculty.id))
    if holder is not None:
        raise ConflictError("This staff ID is already linked to another Kairos account. Contact your administrator.")
    client = client or get_client()
    if not db.scalar(select(ClassSection.id).limit(1)):
        sync_catalog(db, client)
    faculty.employee_code, faculty.college_linked_at = staff_id, utcnow()
    db.commit()
    count = sync_faculty(db, faculty, client)
    _record(db, "faculty", "link", events=0, students=0, recalculated=0, message=f"Linked staff {staff_id}")
    return count


# --- change feed ---------------------------------------------------------------------------------------
@dataclass
class RunResult:
    events: int = 0
    students: int = 0
    recalculated: int = 0
    faculty: int = 0
    catalog: bool = False
    skipped: bool = False
    error: str | None = None


def _record(db: Session, kind: str, trigger: str, *, events: int, students: int, recalculated: int,
            message: str = "", status: str = "ok", started=None) -> SyncRun:
    run = SyncRun(kind=kind, trigger=trigger, status=status, events=events, students=students,
                  recalculated=recalculated, message=message[:500], started_at=started or utcnow(),
                  finished_at=utcnow())
    db.add(run)
    db.commit()
    return run


def process_changes(db: Session, trigger: str, client: CollegeClient | None = None) -> RunResult:
    """Drain the college change feed from our cursor. Safe to call from several workers at once."""
    if not acquire_lease(db):
        return RunResult(skipped=True)
    started = utcnow()
    result = RunResult()
    try:
        client = client or get_client()
        cursor = int(get_state(db, CURSOR_KEY) or 0)
        prns: set[str] = set()
        staff_ids: set[str] = set()
        catalog = False
        for _ in range(MAX_PAGES_PER_RUN):
            page = client.changes(cursor)
            for event in page["events"]:
                result.events += 1
                if event["kind"] == "catalog":
                    catalog = True
                elif event["kind"] == "staff" and event.get("staff_id"):
                    staff_ids.add(event["staff_id"])
                elif event.get("prn"):
                    prns.add(event["prn"].upper())
            cursor = page["last_id"]
            if not page["has_more"]:
                break
        if catalog:
            sync_catalog(db, client)
            result.catalog = True
        if prns:
            for student in db.scalars(select(StudentProfile).where(StudentProfile.prn.in_(sorted(prns)))).all():
                try:
                    outcome = sync_student(db, student, client)
                except CollegeError as exc:  # e.g. the student left the college: skip, keep going
                    db.rollback()
                    log.warning("Skipping PRN %s: %s", student.prn, exc.message)
                    continue
                result.students += 1
                result.recalculated += int(outcome.recalculated)
        if staff_ids:
            for faculty in db.scalars(select(FacultyProfile).where(FacultyProfile.employee_code.in_(sorted(staff_ids)))).all():
                sync_faculty(db, faculty, client)
                result.faculty += 1
        set_state(db, CURSOR_KEY, str(cursor))
        set_state(db, LAST_CHECK_KEY, utcnow().isoformat(timespec="seconds"))
        db.commit()
        if result.events:
            _record(db, "changes", trigger, events=result.events, students=result.students,
                    recalculated=result.recalculated, started=started,
                    message="Catalog refreshed. " if result.catalog else "")
    except Exception as exc:  # recorded for the admin page; the next run retries from the same cursor
        db.rollback()
        result.error = getattr(exc, "message", None) or str(exc) or exc.__class__.__name__
        log.warning("College sync failed: %s", result.error)
        _record(db, "changes", trigger, events=result.events, students=result.students,
                recalculated=result.recalculated, status="error", message=result.error, started=started)
    finally:
        release_lease(db)
    return result


def full_sync(db: Session, trigger: str = "manual", client: CollegeClient | None = None) -> RunResult:
    """Re-import the catalog, every linked student and every linked faculty member."""
    if not acquire_lease(db):
        return RunResult(skipped=True)
    started = utcnow()
    result = RunResult()
    try:
        client = client or get_client()
        sync_catalog(db, client)
        result.catalog = True
        for student in db.scalars(select(StudentProfile).where(StudentProfile.prn.is_not(None))).all():
            outcome = sync_student(db, student, client)
            result.students += 1
            result.recalculated += int(outcome.recalculated)
        for faculty in db.scalars(select(FacultyProfile).where(FacultyProfile.college_linked_at.is_not(None))).all():
            sync_faculty(db, faculty, client)
            result.faculty += 1
        _record(db, "full", trigger, events=0, students=result.students, recalculated=result.recalculated,
                started=started, message=f"{result.faculty} faculty refreshed.")
    except Exception as exc:
        db.rollback()
        result.error = getattr(exc, "message", None) or str(exc) or exc.__class__.__name__
        _record(db, "full", trigger, events=0, students=result.students, recalculated=result.recalculated,
                status="error", message=result.error, started=started)
    finally:
        release_lease(db)
    return result


def advance_cursor_to_latest(db: Session, client: CollegeClient | None = None) -> int:
    """After a full import (e.g. the demo seed), skip past changes that are already reflected."""
    client = client or get_client()
    cursor = int(get_state(db, CURSOR_KEY) or 0)
    for _ in range(1000):
        page = client.changes(cursor, limit=5000)
        cursor = page["last_id"]
        if not page["has_more"]:
            break
    set_state(db, CURSOR_KEY, str(cursor))
    db.commit()
    return cursor
