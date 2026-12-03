"""Institution, curriculum and the student's academic data."""

from __future__ import annotations

from typing import TYPE_CHECKING

from datetime import date, datetime

from sqlalchemy import (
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

from app.core.time import utcnow
from app.db.base import Base, CreatedAtMixin, TimestampMixin, str_enum
from app.models.enums import AssessmentComponent, StudySource, SubjectCategory

if TYPE_CHECKING:  # imports for type checkers only (relationships resolve by name at runtime)
    from app.models.identity import StudentProfile


class Institution(CreatedAtMixin, Base):
    __tablename__ = "institutions"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    city: Mapped[str] = mapped_column(String(100), default="")


class ClassSection(CreatedAtMixin, Base):
    __tablename__ = "class_sections"
    __table_args__ = (UniqueConstraint("institution_id", "code", "academic_year"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(ForeignKey("institutions.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(120))
    program: Mapped[str] = mapped_column(String(120))
    year_of_study: Mapped[int] = mapped_column(Integer)
    semester: Mapped[int] = mapped_column(Integer)
    academic_year: Mapped[str] = mapped_column(String(9))

    institution: Mapped[Institution] = relationship()
    curriculum: Mapped[list["ClassSubject"]] = relationship(back_populates="class_section", cascade="all, delete-orphan")


class Subject(CreatedAtMixin, Base):
    __tablename__ = "subjects"
    __table_args__ = (
        CheckConstraint("credits BETWEEN 1 AND 10", name="credits_range"),
        CheckConstraint("internal_max > 0", name="internal_max_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    category: Mapped[SubjectCategory] = mapped_column(str_enum(SubjectCategory, "subject_category"))
    credits: Mapped[int] = mapped_column(Integer, default=3)
    has_lab: Mapped[bool] = mapped_column(Boolean, default=False)
    internal_max: Mapped[float] = mapped_column(Float, default=30)
    lab_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    lectures_per_week: Mapped[int] = mapped_column(Integer, default=3)
    description: Mapped[str] = mapped_column(Text, default="")
    prerequisite_code: Mapped[str | None] = mapped_column(String(20), nullable=True)  # set by the college catalog

    topics: Mapped[list["Topic"]] = relationship(
        back_populates="subject", order_by="Topic.position", cascade="all, delete-orphan"
    )


class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (UniqueConstraint("subject_id", "name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    unit_no: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(150))
    weightage_pct: Mapped[float] = mapped_column(Float, default=0)
    position: Mapped[int] = mapped_column(Integer, default=0)

    subject: Mapped[Subject] = relationship(back_populates="topics")


class ClassSubject(Base):
    """A subject in a class's curriculum, with its examination date."""

    __tablename__ = "class_subjects"
    __table_args__ = (UniqueConstraint("class_section_id", "subject_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    class_section_id: Mapped[int] = mapped_column(ForeignKey("class_sections.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    exam_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_lectures: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_elective: Mapped[bool] = mapped_column(Boolean, default=False)

    class_section: Mapped[ClassSection] = relationship(back_populates="curriculum")
    subject: Mapped[Subject] = relationship(lazy="joined")


class StudentSubject(TimestampMixin, Base):
    """A student's enrolment in a subject; academic records hang off this row."""

    __tablename__ = "student_subjects"
    __table_args__ = (
        UniqueConstraint("student_id", "subject_id"),
        CheckConstraint("self_reported_weekly_hours IS NULL OR self_reported_weekly_hours BETWEEN 0 AND 60",
                        name="self_reported_hours_range"),
        CheckConstraint("prerequisite_pct IS NULL OR prerequisite_pct BETWEEN 0 AND 100", name="prerequisite_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    class_subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("class_subjects.id", ondelete="SET NULL"), nullable=True
    )
    self_reported_weekly_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    prerequisite_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")

    student: Mapped["StudentProfile"] = relationship(back_populates="subjects")
    subject: Mapped[Subject] = relationship(lazy="joined")
    class_subject: Mapped[ClassSubject | None] = relationship()


class AcademicRecord(TimestampMixin, Base):
    """One internal assessment (unit test, mid-sem, quiz, lab evaluation...)."""

    __tablename__ = "academic_records"
    __table_args__ = (
        CheckConstraint("max_marks > 0 AND max_marks <= 200", name="max_marks_range"),
        CheckConstraint("marks_obtained >= 0 AND marks_obtained <= max_marks", name="marks_within_max"),
        Index("ix_academic_records_ss_date", "student_subject_id", "assessed_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_subject_id: Mapped[int] = mapped_column(ForeignKey("student_subjects.id", ondelete="CASCADE"))
    component: Mapped[AssessmentComponent] = mapped_column(str_enum(AssessmentComponent, "assessment_component"))
    title: Mapped[str] = mapped_column(String(80))
    marks_obtained: Mapped[float] = mapped_column(Float)
    max_marks: Mapped[float] = mapped_column(Float)
    assessed_on: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")
    external_ref: Mapped[str | None] = mapped_column(String(40), nullable=True)  # college assessment id


class AttendanceRecord(CreatedAtMixin, Base):
    """Cumulative attendance snapshot (attended / held so far) on a date."""

    __tablename__ = "attendance_records"
    __table_args__ = (
        CheckConstraint("lectures_held > 0", name="held_positive"),
        CheckConstraint("lectures_attended >= 0 AND lectures_attended <= lectures_held", name="attended_within_held"),
        Index("ix_attendance_records_ss_date", "student_subject_id", "recorded_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_subject_id: Mapped[int] = mapped_column(ForeignKey("student_subjects.id", ondelete="CASCADE"))
    lectures_attended: Mapped[int] = mapped_column(Integer)
    lectures_held: Mapped[int] = mapped_column(Integer)
    recorded_on: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")


class AssignmentRecord(CreatedAtMixin, Base):
    """Cumulative assignment snapshot (completed / given so far) on a date."""

    __tablename__ = "assignment_records"
    __table_args__ = (
        CheckConstraint("total_assignments >= 0", name="total_non_negative"),
        CheckConstraint("completed_assignments >= 0 AND completed_assignments <= total_assignments",
                        name="completed_within_total"),
        Index("ix_assignment_records_ss_date", "student_subject_id", "recorded_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_subject_id: Mapped[int] = mapped_column(ForeignKey("student_subjects.id", ondelete="CASCADE"))
    completed_assignments: Mapped[int] = mapped_column(Integer)
    total_assignments: Mapped[int] = mapped_column(Integer)
    recorded_on: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")


class StudyRecord(CreatedAtMixin, Base):
    """One logged study session."""

    __tablename__ = "study_records"
    __table_args__ = (
        CheckConstraint("minutes > 0 AND minutes <= 960", name="minutes_range"),
        Index("ix_study_records_ss_date", "student_subject_id", "studied_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_subject_id: Mapped[int] = mapped_column(ForeignKey("student_subjects.id", ondelete="CASCADE"))
    studied_on: Mapped[date] = mapped_column(Date)
    minutes: Mapped[int] = mapped_column(Integer)
    source: Mapped[StudySource] = mapped_column(str_enum(StudySource, "study_source"), default=StudySource.MANUAL)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    note: Mapped[str] = mapped_column(String(200), default="")


class PreviousPerformance(TimestampMixin, Base):
    __tablename__ = "previous_performance"
    __table_args__ = (
        UniqueConstraint("student_id", "semester"),
        CheckConstraint("sgpa IS NULL OR sgpa BETWEEN 0 AND 10", name="sgpa_range"),
        CheckConstraint("percentage IS NULL OR percentage BETWEEN 0 AND 100", name="percentage_range"),
        CheckConstraint("backlogs >= 0", name="backlogs_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), index=True)
    semester: Mapped[int] = mapped_column(Integer)
    sgpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    backlogs: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")


class TopicRating(Base):
    """Confidence in a syllabus topic (1 = weak .. 5 = strong).

    ``source`` is "self" when the student rated it, or "college" when it was derived from their graded
    Assignment Portal work on that unit (a student's own rating always wins).
    """

    __tablename__ = "topic_ratings"
    __table_args__ = (
        UniqueConstraint("student_id", "topic_id"),
        CheckConstraint("confidence BETWEEN 1 AND 5", name="confidence_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"), index=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"))
    confidence: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(10), default="self", server_default="self")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ExamResult(CreatedAtMixin, Base):
    """Actual end-semester result, recorded after the exam (accuracy tracking + future training data)."""

    __tablename__ = "exam_results"
    __table_args__ = (CheckConstraint("score BETWEEN 0 AND 100", name="score_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_subject_id: Mapped[int] = mapped_column(
        ForeignKey("student_subjects.id", ondelete="CASCADE"), unique=True
    )
    score: Mapped[float] = mapped_column(Float)
    notes: Mapped[str] = mapped_column(String(200), default="")
