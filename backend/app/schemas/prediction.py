from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel, UTCDateTime


class FactorOut(BaseModel):
    feature: str
    label: str
    value: float | None = None
    display_value: str
    contribution: float
    direction: str
    actionable: bool
    sentence: str


class OverallFactorOut(BaseModel):
    feature: str
    label: str
    contribution: float
    direction: str
    sentence: str
    most_affected_subject: str | None = None


class FlagOut(BaseModel):
    code: str
    severity: str
    label: str
    detail: str


class SubjectRefOut(BaseModel):
    id: int
    code: str
    name: str
    category: str
    credits: int
    has_lab: bool


class SubjectExplanationOut(BaseModel):
    base_value: float
    factors: list[FactorOut]


class SubjectPredictionOut(BaseModel):
    subject: SubjectRefOut
    predicted_score: float
    interval_low: float
    interval_high: float
    pass_probability: float
    risk_level: str
    priority_score: float
    priority_rank: int
    change: float | None
    previous_risk_level: str | None
    data_completeness: float
    metrics: dict[str, Any]
    flags: list[FlagOut]
    exam_date: date | None
    explanation: SubjectExplanationOut | None


class OverallOut(BaseModel):
    score: float
    interval_low: float
    interval_high: float
    pass_probability: float
    risk_level: str
    reliability: str
    data_completeness: float
    base_value: float | None
    target_score: int


class ChangeOut(BaseModel):
    previous_id: int
    previous_score: float
    delta: float
    previous_risk_level: str
    previous_created_at: UTCDateTime


class PredictionOut(BaseModel):
    id: int
    created_at: UTCDateTime
    trigger: str
    model_version: str
    overall: OverallOut
    change: ChangeOut | None
    summary: str
    factors: list[OverallFactorOut]
    subjects: list[SubjectPredictionOut]
    weak_subject_ids: list[int]
    strong_subject_ids: list[int]
    disclaimer: str


class HistorySubjectOut(BaseModel):
    subject_id: int
    code: str
    name: str
    predicted_score: float
    risk_level: str


class HistoryPointOut(BaseModel):
    id: int
    created_at: UTCDateTime
    trigger: str
    overall_score: float
    interval_low: float
    interval_high: float
    pass_probability: float
    risk_level: str
    subjects: list[HistorySubjectOut]


class WhatIfIn(BaseModel):
    subject_id: int
    study_hours_per_week: float | None = Field(default=None, ge=0, le=25)
    attendance_pct: float | None = Field(default=None, ge=0, le=100)
    assignment_completion_pct: float | None = Field(default=None, ge=0, le=100)
    internal_pct: float | None = Field(default=None, ge=0, le=100)
    lab_pct: float | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def _has_change(self):
        if all(getattr(self, f) is None for f in ("study_hours_per_week", "attendance_pct", "assignment_completion_pct",
                                                  "internal_pct", "lab_pct")):
            raise ValueError("Change at least one input")
        return self

    def changes(self) -> dict[str, float]:
        return self.model_dump(exclude={"subject_id"}, exclude_none=True)


class ScenarioOut(BaseModel):
    predicted_score: float
    interval_low: float
    interval_high: float
    pass_probability: float
    risk_level: str


class WhatIfOut(BaseModel):
    subject_id: int
    inputs: dict[str, float | None]
    scenario_inputs: dict[str, float | None]
    baseline: ScenarioOut
    scenario: ScenarioOut
    delta: float
    note: str


class RecommendationOut(ORMModel):
    id: int
    subject_id: int | None
    subject_name: str | None = None
    rec_type: str
    title: str
    rationale: str
    steps: list[str]
    estimated_impact: float | None
    priority: int
    effort_minutes_per_week: int | None
    status: str
    helpful: bool | None
    created_at: UTCDateTime

    @model_validator(mode="before")
    @classmethod
    def _subject_name(cls, data: Any):
        if hasattr(data, "subject") and not isinstance(data, dict):
            subject = data.subject
            return {**{k: getattr(data, k) for k in cls.model_fields if hasattr(data, k)},
                    "subject_name": subject.name if subject else None}
        return data


class RecommendationUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(active|completed|dismissed)$")
    helpful: bool | None = None
