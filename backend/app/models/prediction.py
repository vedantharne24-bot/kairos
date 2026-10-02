"""Model registry, prediction runs, per-subject predictions and their explanations."""

from __future__ import annotations

from typing import TYPE_CHECKING

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base, CreatedAtMixin, str_enum
from app.models.enums import PredictionTrigger, Reliability, RiskLevel

if TYPE_CHECKING:  # imports for type checkers only (relationships resolve by name at runtime)
    from app.models.academic import Subject


class ModelVersion(Base):
    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(60), unique=True)
    regression_algorithm: Mapped[str] = mapped_column(String(60))
    classification_algorithm: Mapped[str] = mapped_column(String(60))
    dataset_version: Mapped[str] = mapped_column(String(60))
    is_synthetic_data: Mapped[bool] = mapped_column(Boolean, default=True)
    trained_at: Mapped[datetime] = mapped_column(DateTime)
    metrics: Mapped[dict] = mapped_column(JSON)
    artifact_path: Mapped[str] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    registered_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Prediction(CreatedAtMixin, Base):
    """One prediction run for a student across all enrolled subjects."""

    __tablename__ = "predictions"
    __table_args__ = (Index("ix_predictions_student_created", "student_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id", ondelete="CASCADE"))
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id", ondelete="RESTRICT"))
    overall_score: Mapped[float] = mapped_column(Float)
    interval_low: Mapped[float] = mapped_column(Float)
    interval_high: Mapped[float] = mapped_column(Float)
    pass_probability: Mapped[float] = mapped_column(Float)  # probability of clearing every subject
    risk_level: Mapped[RiskLevel] = mapped_column(str_enum(RiskLevel, "risk_level"))
    reliability: Mapped[Reliability] = mapped_column(str_enum(Reliability, "reliability"))
    data_completeness: Mapped[float] = mapped_column(Float)
    trigger: Mapped[PredictionTrigger] = mapped_column(str_enum(PredictionTrigger, "prediction_trigger"))
    is_superseded: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    input_hash: Mapped[str] = mapped_column(String(64))

    model_version: Mapped[ModelVersion] = relationship(lazy="joined")
    subjects: Mapped[list["SubjectPrediction"]] = relationship(
        back_populates="prediction", cascade="all, delete-orphan", order_by="SubjectPrediction.priority_rank"
    )


class SubjectPrediction(Base):
    __tablename__ = "subject_predictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    prediction_id: Mapped[int] = mapped_column(ForeignKey("predictions.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    predicted_score: Mapped[float] = mapped_column(Float)
    interval_low: Mapped[float] = mapped_column(Float)
    interval_high: Mapped[float] = mapped_column(Float)
    pass_probability: Mapped[float] = mapped_column(Float)
    risk_level: Mapped[RiskLevel] = mapped_column(str_enum(RiskLevel, "risk_level"))
    priority_score: Mapped[float] = mapped_column(Float)
    priority_rank: Mapped[int] = mapped_column(Integer)
    base_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    data_completeness: Mapped[float] = mapped_column(Float)
    features: Mapped[dict] = mapped_column(JSON)  # model inputs + context snapshot at prediction time
    flags: Mapped[list] = mapped_column(JSON, default=list)  # reasons the subject needs attention

    prediction: Mapped[Prediction] = relationship(back_populates="subjects")
    subject: Mapped["Subject"] = relationship(lazy="joined")
    explanations: Mapped[list["PredictionExplanation"]] = relationship(
        back_populates="subject_prediction", cascade="all, delete-orphan", order_by="PredictionExplanation.rank"
    )


class PredictionExplanation(Base):
    """One feature's Shapley contribution (in marks) to a subject prediction."""

    __tablename__ = "prediction_explanations"

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_prediction_id: Mapped[int] = mapped_column(
        ForeignKey("subject_predictions.id", ondelete="CASCADE", name="fk_pred_expl_subject_prediction_id"), index=True
    )
    feature: Mapped[str] = mapped_column(String(40))
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    contribution: Mapped[float] = mapped_column(Float)
    rank: Mapped[int] = mapped_column(Integer)

    subject_prediction: Mapped[SubjectPrediction] = relationship(back_populates="explanations")
