"""Recommendations and study plans."""

from __future__ import annotations

from typing import TYPE_CHECKING

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base, TimestampMixin, str_enum
from app.models.enums import PlanStatus, RecommendationStatus, TaskStatus, TaskType

if TYPE_CHECKING:  # imports for type checkers only (relationships resolve by name at runtime)
    from app.models.academic import Subject, Topic


class Recommendation(TimestampMixin, Base):
    __tablename__ = "recommendations"
    __table_args__ = (Index("ix_recommendations_student_status", "student_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"))
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True)
    subject_id: Mapped[int | None] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), nullable=True)
    rec_type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    rationale: Mapped[str] = mapped_column(Text)
    steps: Mapped[list] = mapped_column(JSON, default=list)
    estimated_impact: Mapped[float | None] = mapped_column(Float, nullable=True)  # model-estimated marks
    priority: Mapped[int] = mapped_column(Integer)  # 1 (do first) .. 5
    effort_minutes_per_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[RecommendationStatus] = mapped_column(
        str_enum(RecommendationStatus, "recommendation_status"), default=RecommendationStatus.ACTIVE
    )
    helpful: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    subject: Mapped["Subject | None"] = relationship(lazy="joined")


class StudyPlan(Base):
    __tablename__ = "study_plans"
    __table_args__ = (Index("ix_study_plans_student_start", "student_id", "week_start"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"))
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True)
    week_start: Mapped[date] = mapped_column(Date)
    week_end: Mapped[date] = mapped_column(Date)
    total_planned_minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[PlanStatus] = mapped_column(str_enum(PlanStatus, "plan_status"), default=PlanStatus.ACTIVE)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    generated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    tasks: Mapped[list["StudyPlanTask"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan",
        order_by="(StudyPlanTask.scheduled_date, StudyPlanTask.position)",
    )


class StudyPlanTask(TimestampMixin, Base):
    __tablename__ = "study_plan_tasks"
    __table_args__ = (CheckConstraint("duration_minutes BETWEEN 10 AND 480", name="duration_range"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("study_plans.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"))
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    task_type: Mapped[TaskType] = mapped_column(str_enum(TaskType, "task_type"))
    scheduled_date: Mapped[date] = mapped_column(Date)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[TaskStatus] = mapped_column(str_enum(TaskStatus, "task_status"), default=TaskStatus.PENDING)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False)
    study_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("study_records.id", ondelete="SET NULL"), nullable=True
    )
    rationale: Mapped[str] = mapped_column(Text, default="")

    plan: Mapped[StudyPlan] = relationship(back_populates="tasks")
    subject: Mapped["Subject"] = relationship(lazy="joined")
    topic: Mapped["Topic | None"] = relationship(lazy="joined")
