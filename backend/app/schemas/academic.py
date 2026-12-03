from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.enums import AssessmentComponent, SubjectCategory
from app.schemas.common import ORMModel, UTCDateTime


class SubjectOut(ORMModel):
    id: int
    code: str
    name: str
    category: SubjectCategory
    credits: int
    has_lab: bool
    internal_max: float
    lab_max: float | None = None
    lectures_per_week: int


class TopicOut(BaseModel):
    id: int
    name: str
    unit_no: int
    weightage_pct: float
    confidence: int | None = None
    confidence_source: str | None = None  # "self" or "college" (derived from graded Assignment Portal work)


class AssessmentIn(BaseModel):
    component: AssessmentComponent
    title: str = Field(min_length=1, max_length=80)
    marks_obtained: float = Field(ge=0, le=200)
    max_marks: float = Field(gt=0, le=200)
    assessed_on: date

    @model_validator(mode="after")
    def _within_max(self):
        if self.marks_obtained > self.max_marks:
            raise ValueError("Marks obtained cannot exceed the maximum marks")
        return self


class AssessmentUpdate(BaseModel):
    component: AssessmentComponent | None = None
    title: str | None = Field(default=None, min_length=1, max_length=80)
    marks_obtained: float | None = Field(default=None, ge=0, le=200)
    max_marks: float | None = Field(default=None, gt=0, le=200)
    assessed_on: date | None = None


class AssessmentOut(ORMModel):
    id: int
    component: AssessmentComponent
    title: str
    marks_obtained: float
    max_marks: float
    assessed_on: date
    source: str = "manual"


class AttendanceIn(BaseModel):
    lectures_attended: int = Field(ge=0, le=500)
    lectures_held: int = Field(ge=1, le=500)
    recorded_on: date | None = None

    @model_validator(mode="after")
    def _within_held(self):
        if self.lectures_attended > self.lectures_held:
            raise ValueError("Lectures attended cannot exceed lectures held")
        return self


class AttendanceOut(ORMModel):
    id: int
    lectures_attended: int
    lectures_held: int
    recorded_on: date
    source: str = "manual"


class AssignmentIn(BaseModel):
    completed_assignments: int = Field(ge=0, le=100)
    total_assignments: int = Field(ge=0, le=100)
    recorded_on: date | None = None

    @model_validator(mode="after")
    def _within_total(self):
        if self.completed_assignments > self.total_assignments:
            raise ValueError("Completed assignments cannot exceed the total")
        return self


class AssignmentOut(ORMModel):
    id: int
    completed_assignments: int
    total_assignments: int
    recorded_on: date
    source: str = "manual"


class StudyLogIn(BaseModel):
    minutes: int = Field(ge=5, le=960)
    studied_on: date | None = None
    topic_id: int | None = None
    note: str = Field(default="", max_length=200)


class StudyLogOut(ORMModel):
    id: int
    studied_on: date
    minutes: int
    source: str
    topic_id: int | None
    note: str
    created_at: UTCDateTime


class SubjectDetailsIn(BaseModel):
    self_reported_weekly_hours: float | None = Field(default=None, ge=0, le=40)
    prerequisite_pct: float | None = Field(default=None, ge=0, le=100)


class TopicRatingIn(BaseModel):
    confidence: int = Field(ge=1, le=5)


class EnrolmentIn(BaseModel):
    active: bool


class SubjectDataOut(BaseModel):
    subject: SubjectOut
    exam_date: date | None
    planned_lectures: int | None
    self_reported_weekly_hours: float | None
    prerequisite_pct: float | None
    features: dict[str, Any]
    attendance: dict[str, int] | None
    assignments: dict[str, int] | None
    assessments: list[dict[str, Any]]
    study_source: str | None
    study_minutes_last_7d: int
    completeness: float
    counts: dict[str, int]
    topics: list[TopicOut]
    source: str = "manual"  # "college" when enrolment and records are synced from the college ERP


class AvailableSubjectOut(BaseModel):
    subject_id: int
    code: str
    name: str
    category: str
    credits: int
    has_lab: bool
    is_elective: bool
    exam_date: date | None
    enrolled: bool
