from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel, UTCDateTime


class AlertOut(ORMModel):
    id: int
    alert_type: str
    severity: str
    title: str
    message: str
    subject_id: int | None
    subject_name: str | None = None
    is_read: bool
    read_at: UTCDateTime | None
    created_at: UTCDateTime
    details: dict[str, Any]
    channels: list[str] = []

    @model_validator(mode="before")
    @classmethod
    def _flatten(cls, data: Any):
        if not isinstance(data, dict):
            return {
                "id": data.id, "alert_type": data.alert_type, "severity": data.severity.value, "title": data.title,
                "message": data.message, "subject_id": data.subject_id,
                "subject_name": data.subject.name if data.subject else None, "is_read": data.is_read,
                "read_at": data.read_at, "created_at": data.created_at, "details": data.details or {},
                "channels": getattr(data, "channels", []),
            }
        return data


class AlertCountOut(BaseModel):
    unread: int
    critical_unread: int


class ReportSummaryOut(BaseModel):
    id: int
    week_start: date
    week_end: date
    generated_at: UTCDateTime
    overall_score: float | None
    change: float | None
    risk_level: str | None


class ReportOut(BaseModel):
    id: int
    week_start: date
    week_end: date
    generated_at: UTCDateTime
    content: dict[str, Any]


class SettingOut(BaseModel):
    key: str
    value: float
    default: float
    minimum: float
    maximum: float
    group: str
    label: str
    description: str
    is_integer: bool


class SettingsUpdate(BaseModel):
    values: dict[str, float] = Field(min_length=1)


class FacultyAssignmentOut(BaseModel):
    id: int
    faculty_id: int
    faculty_name: str
    faculty_email: str
    class_section_id: int
    class_code: str
    subject_id: int | None
    subject_code: str | None
    subject_name: str | None
    role: str
    source: str = "manual"  # "college" = follows the college timetable automatically


class CurriculumEntryOut(BaseModel):
    id: int
    subject_id: int
    code: str
    name: str
    exam_date: date | None
    planned_lectures: int | None
    is_elective: bool


class AdminClassOut(BaseModel):
    id: int
    code: str
    name: str
    program: str
    semester: int
    academic_year: str
    institution: str | None
    student_count: int
    curriculum: list[CurriculumEntryOut]
    faculty: list[FacultyAssignmentOut]


class ClassSubjectUpdate(BaseModel):
    exam_date: date | None = None
    planned_lectures: int | None = Field(default=None, ge=1, le=300)
    is_elective: bool | None = None


class AdminFacultyOut(BaseModel):
    id: int
    name: str
    email: str
    department: str
    designation: str
    employee_code: str | None
    assignments: list[FacultyAssignmentOut]
    college_linked: bool = False


class FacultyAssignmentIn(BaseModel):
    faculty_id: int
    class_section_id: int
    subject_id: int | None = None
