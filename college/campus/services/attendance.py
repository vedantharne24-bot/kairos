"""Lecture attendance: live check-in codes, roster corrections, and per-student summaries.

A lecture counts once its session is closed. Closing marks everyone who did not check in as absent,
so teachers never tick a roster unless they want to correct something.
"""

from __future__ import annotations

import secrets
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from campus import changes
from campus.config import local_today, utcnow
from campus.models import AttendanceMark, Enrollment, LectureSession, Offering, Student

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I confusion
CODE_LENGTH = 6
CODE_MINUTES = 15


class AttendanceError(ValueError):
    pass


def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def open_session(db: Session, offering: Offering) -> LectureSession | None:
    return db.scalar(select(LectureSession).where(LectureSession.offering_id == offering.id,
                                                  LectureSession.closed_at.is_(None))
                     .order_by(LectureSession.id.desc()))


def start_session(db: Session, offering: Offering, topic: str = "", held_on: date | None = None) -> LectureSession:
    existing = open_session(db, offering)
    if existing is not None:
        return existing
    session = LectureSession(offering_id=offering.id, held_on=held_on or local_today(), topic=topic.strip()[:150],
                             checkin_code=_new_code(), code_expires_at=utcnow() + timedelta(minutes=CODE_MINUTES))
    db.add(session)
    db.commit()
    return session


def refresh_code(db: Session, session: LectureSession) -> None:
    if not session.is_open:
        raise AttendanceError("This lecture is already closed.")
    session.checkin_code = _new_code()
    session.code_expires_at = utcnow() + timedelta(minutes=CODE_MINUTES)
    db.commit()


def check_in(db: Session, student: Student, code: str) -> LectureSession:
    code = "".join(code.split()).upper()
    session = db.scalar(select(LectureSession).where(LectureSession.checkin_code == code,
                                                     LectureSession.closed_at.is_(None)))
    if session is None or session.code_expires_at is None or session.code_expires_at < utcnow():
        raise AttendanceError("That code is not valid any more. Ask your teacher for the current code.")
    enrolled = db.scalar(select(Enrollment.id).where(Enrollment.student_id == student.id,
                                                     Enrollment.offering_id == session.offering_id))
    if not enrolled:
        raise AttendanceError("You are not enrolled in this course.")
    mark = db.scalar(select(AttendanceMark).where(AttendanceMark.session_id == session.id,
                                                  AttendanceMark.student_id == student.id))
    if mark is None:
        db.add(AttendanceMark(session_id=session.id, student_id=student.id, present=True, method="code"))
    else:
        mark.present, mark.method, mark.marked_at = True, "code", utcnow()
    db.commit()
    return session


def enrolled_students(db: Session, offering: Offering) -> list[Student]:
    return list(db.scalars(select(Student).join(Enrollment).where(Enrollment.offering_id == offering.id)
                           .order_by(Student.roll_no)))


def close_session(db: Session, session: LectureSession) -> int:
    """Close the lecture: everyone without a mark is absent. Returns the number present."""
    if not session.is_open:
        raise AttendanceError("This lecture is already closed.")
    students = enrolled_students(db, session.offering)
    marked = {m.student_id: m for m in session.marks}
    for student in students:
        if student.id not in marked:
            db.add(AttendanceMark(session_id=session.id, student_id=student.id, present=False, method="auto"))
    session.closed_at, session.checkin_code, session.code_expires_at = utcnow(), None, None
    changes.emit_for_offering(db, "attendance", session.offering, students)
    db.commit()
    changes.notify()
    return sum(1 for m in marked.values() if m.present)


def save_roster(db: Session, session: LectureSession, present_ids: set[int]) -> None:
    """Teacher correction (or a fully manual roll call). Closes the session if it was open."""
    students = enrolled_students(db, session.offering)
    marked = {m.student_id: m for m in session.marks}
    changed: list[Student] = []
    for student in students:
        present = student.id in present_ids
        mark = marked.get(student.id)
        if mark is None:
            db.add(AttendanceMark(session_id=session.id, student_id=student.id, present=present, method="manual"))
            changed.append(student)
        elif mark.present != present:
            mark.present, mark.method, mark.marked_at = present, "manual", utcnow()
            changed.append(student)
    was_open = session.is_open
    if was_open:
        session.closed_at, session.checkin_code, session.code_expires_at = utcnow(), None, None
    # Closing changes every student's lectures-held count; a correction only affects the changed marks.
    changes.emit_for_offering(db, "attendance", session.offering, students if was_open else changed)
    db.commit()
    changes.notify()


@dataclass
class AttendanceSummary:
    attended: int
    held: int

    @property
    def pct(self) -> float | None:
        return None if self.held == 0 else round(self.attended / self.held * 100, 1)


def summaries_for_offering(db: Session, offering: Offering) -> dict[int, AttendanceSummary]:
    totals: dict[int, AttendanceSummary] = defaultdict(lambda: AttendanceSummary(0, 0))
    rows = db.execute(select(AttendanceMark.student_id, AttendanceMark.present)
                      .join(LectureSession).where(LectureSession.offering_id == offering.id,
                                                  LectureSession.closed_at.is_not(None)))
    for student_id, present in rows:
        summary = totals[student_id]
        summary.held += 1
        summary.attended += int(present)
    return totals


def student_sessions(db: Session, student: Student) -> dict[int, list[tuple[LectureSession, bool]]]:
    """Closed lectures per offering with the student's presence, oldest first."""
    result: dict[int, list[tuple[LectureSession, bool]]] = defaultdict(list)
    rows = db.execute(select(LectureSession, AttendanceMark.present).join(AttendanceMark)
                      .where(AttendanceMark.student_id == student.id, LectureSession.closed_at.is_not(None))
                      .order_by(LectureSession.held_on, LectureSession.id))
    for session, present in rows:
        result[session.offering_id].append((session, present))
    return result
