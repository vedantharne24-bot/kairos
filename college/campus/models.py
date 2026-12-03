"""College ERP schema: people, curriculum, attendance, marks, results (SIS) and coursework (LMS)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from campus.config import utcnow
from campus.db import Base

ROLES = ("student", "faculty", "admin")
ASSESSMENT_KINDS = ("unit_test", "mid_sem", "lab", "quiz", "other")
ASSESSMENT_LABELS = {"unit_test": "Unit test", "mid_sem": "Mid-semester", "lab": "Lab evaluation", "quiz": "Class quiz",
                     "other": "Other"}


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("role IN ('student','faculty','admin')", name="role_valid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(10))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    student: Mapped["Student | None"] = relationship(back_populates="user", uselist=False)
    staff: Mapped["Staff | None"] = relationship(back_populates="user", uselist=False)


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    category: Mapped[str] = mapped_column(String(20))  # theory | programming | mathematical
    credits: Mapped[int] = mapped_column(Integer, default=3)
    has_lab: Mapped[bool] = mapped_column(Boolean, default=False)
    internal_max: Mapped[float] = mapped_column(Float, default=30)
    lab_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    lectures_per_week: Mapped[int] = mapped_column(Integer, default=3)
    description: Mapped[str] = mapped_column(Text, default="")
    prerequisite_code: Mapped[str | None] = mapped_column(String(20), nullable=True)

    units: Mapped[list["CourseUnit"]] = relationship(order_by="CourseUnit.unit_no", cascade="all, delete-orphan")


class CourseUnit(Base):
    __tablename__ = "course_units"
    __table_args__ = (UniqueConstraint("course_id", "unit_no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    unit_no: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(150))
    weightage_pct: Mapped[float] = mapped_column(Float, default=0)


class Staff(Base):
    __tablename__ = "staff"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    staff_id: Mapped[str] = mapped_column(String(30), unique=True)
    department: Mapped[str] = mapped_column(String(120), default="")
    designation: Mapped[str] = mapped_column(String(80), default="")

    user: Mapped[User] = relationship(back_populates="staff", lazy="joined")


class ClassSection(Base):
    __tablename__ = "class_sections"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    program: Mapped[str] = mapped_column(String(120))
    year_of_study: Mapped[int] = mapped_column(Integer)
    semester: Mapped[int] = mapped_column(Integer)
    academic_year: Mapped[str] = mapped_column(String(9))
    mentor_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)

    mentor: Mapped[Staff | None] = relationship()
    offerings: Mapped[list["Offering"]] = relationship(back_populates="class_section", order_by="Offering.id")


class Student(Base):
    __tablename__ = "students"
    __table_args__ = (UniqueConstraint("class_id", "roll_no"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    prn: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    roll_no: Mapped[str] = mapped_column(String(20))
    class_id: Mapped[int] = mapped_column(ForeignKey("class_sections.id", ondelete="RESTRICT"), index=True)

    user: Mapped[User] = relationship(back_populates="student", lazy="joined")
    class_section: Mapped[ClassSection] = relationship(lazy="joined")
    enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="student", cascade="all, delete-orphan")


class Offering(Base):
    """A course taught to a class this semester (the unit attendance, marks and coursework hang off)."""

    __tablename__ = "offerings"
    __table_args__ = (UniqueConstraint("class_id", "course_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("class_sections.id", ondelete="CASCADE"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), index=True)
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("staff.id", ondelete="SET NULL"), nullable=True)
    is_elective: Mapped[bool] = mapped_column(Boolean, default=False)
    exam_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_lectures: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lecture_days: Mapped[str] = mapped_column(String(30), default="0,2,4")  # weekday numbers, Monday = 0

    class_section: Mapped[ClassSection] = relationship(back_populates="offerings", lazy="joined")
    course: Mapped[Course] = relationship(lazy="joined")
    teacher: Mapped[Staff | None] = relationship()
    enrollments: Mapped[list["Enrollment"]] = relationship(back_populates="offering", cascade="all, delete-orphan")

    @property
    def label(self) -> str:
        return f"{self.course.code} · {self.class_section.code}"


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (UniqueConstraint("student_id", "offering_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id", ondelete="CASCADE"), index=True)

    student: Mapped[Student] = relationship(back_populates="enrollments")
    offering: Mapped[Offering] = relationship(back_populates="enrollments", lazy="joined")


# --- Student Information System: attendance, marks, results ----------------------------------------
class LectureSession(Base):
    """One lecture. While open, students can check in with the short code (or QR) shown in class."""

    __tablename__ = "lecture_sessions"
    __table_args__ = (Index("ix_lecture_sessions_offering_day", "offering_id", "held_on"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id", ondelete="CASCADE"))
    held_on: Mapped[date] = mapped_column(Date)
    topic: Mapped[str] = mapped_column(String(150), default="")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    checkin_code: Mapped[str | None] = mapped_column(String(8), nullable=True, index=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    offering: Mapped[Offering] = relationship(lazy="joined")
    marks: Mapped[list["AttendanceMark"]] = relationship(back_populates="session", cascade="all, delete-orphan")

    @property
    def is_open(self) -> bool:
        return self.closed_at is None


class AttendanceMark(Base):
    __tablename__ = "attendance_marks"
    __table_args__ = (UniqueConstraint("session_id", "student_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("lecture_sessions.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    present: Mapped[bool] = mapped_column(Boolean)
    method: Mapped[str] = mapped_column(String(10), default="manual")  # code | manual | auto (absent at close)
    marked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    session: Mapped[LectureSession] = relationship(back_populates="marks")


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (CheckConstraint("max_marks > 0 AND max_marks <= 200", name="max_marks_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(String(80))
    max_marks: Mapped[float] = mapped_column(Float)
    held_on: Mapped[date] = mapped_column(Date)

    offering: Mapped[Offering] = relationship(lazy="joined")
    marks: Mapped[list["Mark"]] = relationship(back_populates="assessment", cascade="all, delete-orphan")


class Mark(Base):
    __tablename__ = "marks"
    __table_args__ = (UniqueConstraint("assessment_id", "student_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    marks: Mapped[float | None] = mapped_column(Float, nullable=True)  # None = absent
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    assessment: Mapped[Assessment] = relationship(back_populates="marks")


class SemesterResult(Base):
    __tablename__ = "semester_results"
    __table_args__ = (UniqueConstraint("student_id", "semester"),
                      CheckConstraint("sgpa BETWEEN 0 AND 10", name="sgpa_range"))

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    semester: Mapped[int] = mapped_column(Integer)
    sgpa: Mapped[float] = mapped_column(Float)
    backlogs: Mapped[int] = mapped_column(Integer, default=0)
    declared_on: Mapped[date] = mapped_column(Date)


class CourseResult(Base):
    """Final result of a course from an earlier semester (marksheet line)."""

    __tablename__ = "course_results"
    __table_args__ = (UniqueConstraint("student_id", "course_code"),
                      CheckConstraint("percentage BETWEEN 0 AND 100", name="percentage_range"))

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    course_code: Mapped[str] = mapped_column(String(20))
    semester: Mapped[int] = mapped_column(Integer)
    percentage: Mapped[float] = mapped_column(Float)
    grade: Mapped[str] = mapped_column(String(3))


# --- Assignment Portal (LMS) ---------------------------------------------------------------------
class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (CheckConstraint("kind IN ('submission','quiz')", name="kind_valid"),
                      CheckConstraint("max_marks > 0 AND max_marks <= 100", name="max_marks_range"))

    id: Mapped[int] = mapped_column(primary_key=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12), default="submission")
    title: Mapped[str] = mapped_column(String(120))
    instructions: Mapped[str] = mapped_column(Text, default="")
    unit_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_marks: Mapped[float] = mapped_column(Float, default=10)
    released_at: Mapped[datetime] = mapped_column(DateTime)
    due_at: Mapped[datetime] = mapped_column(DateTime)

    offering: Mapped[Offering] = relationship(lazy="joined")
    questions: Mapped[list["QuizQuestion"]] = relationship(order_by="QuizQuestion.position",
                                                           cascade="all, delete-orphan")
    submissions: Mapped[list["Submission"]] = relationship(back_populates="assignment", cascade="all, delete-orphan")


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    prompt: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(JSON)
    correct_index: Mapped[int] = mapped_column(Integer)


class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (UniqueConstraint("assignment_id", "student_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id", ondelete="CASCADE"), index=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    text_answer: Mapped[str] = mapped_column(Text, default="")
    file_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    stored_file: Mapped[str | None] = mapped_column(String(200), nullable=True)
    answers: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    feedback: Mapped[str] = mapped_column(Text, default="")
    graded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    auto_graded: Mapped[bool] = mapped_column(Boolean, default=False)

    assignment: Mapped[Assignment] = relationship(back_populates="submissions")
    student: Mapped[Student] = relationship(lazy="joined")

    @property
    def is_late(self) -> bool:
        return self.submitted_at > self.assignment.due_at


# --- Integration plumbing ------------------------------------------------------------------------
class ChangeEvent(Base):
    """Append-only change feed read by integrations (``GET /api/v1/changes?after=<id>``)."""

    __tablename__ = "change_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # attendance | marks | results | enrollment | coursework | catalog | staff
    prn: Mapped[str | None] = mapped_column(String(20), nullable=True)
    class_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    course_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    staff_id: Mapped[str | None] = mapped_column(String(30), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class IdentityChallenge(Base):
    """A one-time code emailed to the address on record, proving a person owns a PRN / staff ID."""

    __tablename__ = "identity_challenges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # student | staff
    identifier: Mapped[str] = mapped_column(String(30), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    sent_to: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class OutboxEmail(Base):
    """Every email the ERP sends. Without SMTP this is the development mailbox (/dev/mailbox)."""

    __tablename__ = "outbox_emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    to_address: Mapped[str] = mapped_column(String(255), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    delivered: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
