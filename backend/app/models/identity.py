"""Users, roles, sessions and profiles."""

from __future__ import annotations

from typing import TYPE_CHECKING

from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAtMixin, TimestampMixin, str_enum
from app.models.enums import FacultyRole, RoleName

if TYPE_CHECKING:  # imports for type checkers only (relationships resolve by name at runtime)
    from app.models.academic import ClassSection, StudentSubject, Subject


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[RoleName] = mapped_column(str_enum(RoleName, "role_name"), unique=True)
    description: Mapped[str] = mapped_column(String(200), default="")


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    referral_code: Mapped[str] = mapped_column(String(16), unique=True)
    referred_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    role: Mapped[Role] = relationship(lazy="joined")
    student_profile: Mapped["StudentProfile | None"] = relationship(back_populates="user", uselist=False)
    faculty_profile: Mapped["FacultyProfile | None"] = relationship(back_populates="user", uselist=False)

    @property
    def role_name(self) -> RoleName:
        return self.role.name


class RefreshToken(CreatedAtMixin, Base):
    """Server-side record of issued refresh tokens (hashed), enabling rotation and revocation."""

    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    user_agent: Mapped[str] = mapped_column(String(255), default="")


class StudentProfile(TimestampMixin, Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        UniqueConstraint("class_section_id", "roll_number"),
        CheckConstraint("target_score BETWEEN 40 AND 100", name="target_score_range"),
        CheckConstraint("weekly_study_hours_available BETWEEN 1 AND 80", name="available_hours_range"),
        CheckConstraint("session_minutes BETWEEN 20 AND 180", name="session_minutes_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    class_section_id: Mapped[int | None] = mapped_column(
        ForeignKey("class_sections.id", ondelete="SET NULL"), nullable=True, index=True
    )
    roll_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    program: Mapped[str] = mapped_column(String(120), default="")
    year_of_study: Mapped[int | None] = mapped_column(Integer, nullable=True)
    semester: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_score: Mapped[int] = mapped_column(Integer, default=75)
    weekly_study_hours_available: Mapped[float] = mapped_column(Float, default=14.0)
    study_days: Mapped[str] = mapped_column(String(40), default="mon,tue,wed,thu,fri,sat")
    session_minutes: Mapped[int] = mapped_column(Integer, default=60)
    share_with_faculty: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_email: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    onboarding_step: Mapped[int] = mapped_column(Integer, default=0)
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_daily_check_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    # College ERP link: set once the student proves ownership of the PRN (emailed one-time code).
    prn: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    college_linked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    college_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped[User] = relationship(back_populates="student_profile")
    class_section: Mapped["ClassSection | None"] = relationship()
    subjects: Mapped[list["StudentSubject"]] = relationship(back_populates="student", cascade="all, delete-orphan")

    @property
    def study_day_list(self) -> list[str]:
        return [d for d in self.study_days.split(",") if d]

    @property
    def college_linked(self) -> bool:
        return self.prn is not None


class FacultyProfile(TimestampMixin, Base):
    __tablename__ = "faculty_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    employee_code: Mapped[str | None] = mapped_column(String(30), unique=True, nullable=True)
    department: Mapped[str] = mapped_column(String(120), default="")
    designation: Mapped[str] = mapped_column(String(80), default="")
    college_linked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped[User] = relationship(back_populates="faculty_profile")
    assignments: Mapped[list["FacultyClass"]] = relationship(back_populates="faculty", cascade="all, delete-orphan")


class FacultyClass(Base):
    """Which classes (and optionally which subject in that class) a faculty member may view."""

    __tablename__ = "faculty_classes"
    __table_args__ = (UniqueConstraint("faculty_id", "class_section_id", "subject_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculty_profiles.id", ondelete="CASCADE"), index=True)
    class_section_id: Mapped[int] = mapped_column(ForeignKey("class_sections.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=True)
    role: Mapped[FacultyRole] = mapped_column(str_enum(FacultyRole, "faculty_role"), default=FacultyRole.MENTOR)
    source: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")

    faculty: Mapped[FacultyProfile] = relationship(back_populates="assignments")
    class_section: Mapped["ClassSection"] = relationship()
    subject: Mapped["Subject | None"] = relationship()
