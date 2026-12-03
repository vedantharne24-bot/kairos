from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import UTCDateTime

DayCode = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class ClassSectionOut(BaseModel):
    id: int
    code: str
    name: str
    program: str
    semester: int
    year_of_study: int
    academic_year: str
    institution: str | None = None


class PreviousPerformanceOut(BaseModel):
    id: int
    semester: int
    sgpa: float | None
    percentage: float | None
    backlogs: int
    source: str = "manual"


class ProfileOut(BaseModel):
    full_name: str
    email: str
    class_section: ClassSectionOut | None
    roll_number: str | None
    program: str
    year_of_study: int | None
    semester: int | None
    target_score: int
    weekly_study_hours_available: float
    study_days: list[str]
    session_minutes: int
    share_with_faculty: bool
    notify_email: bool
    notify_whatsapp: bool
    phone: str | None
    onboarding_step: int
    onboarding_completed_at: UTCDateTime | None
    previous_performance: list[PreviousPerformanceOut]
    referral_code: str
    referrals: int
    college: "CollegeLinkOut"


class CollegeLinkOut(BaseModel):
    enabled: bool
    linked: bool
    prn: str | None = None
    linked_at: UTCDateTime | None = None
    synced_at: UTCDateTime | None = None


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    target_score: int | None = Field(default=None, ge=40, le=100)
    weekly_study_hours_available: float | None = Field(default=None, ge=1, le=80)
    study_days: list[DayCode] | None = Field(default=None, min_length=1, max_length=7)
    session_minutes: int | None = Field(default=None, ge=20, le=180)
    share_with_faculty: bool | None = None
    notify_email: bool | None = None
    notify_whatsapp: bool | None = None
    phone: str | None = Field(default=None, pattern=r"^\+?[0-9]{10,15}$")
    onboarding_step: int | None = Field(default=None, ge=0, le=5)


class JoinClassIn(BaseModel):
    class_section_id: int
    roll_number: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9\-/]+$")


class PreviousPerformanceIn(BaseModel):
    semester: int = Field(ge=1, le=10)
    sgpa: float | None = Field(default=None, ge=0, le=10)
    percentage: float | None = Field(default=None, ge=0, le=100)
    backlogs: int = Field(default=0, ge=0, le=20)

    @model_validator(mode="after")
    def _one_measure(self):
        if self.sgpa is None and self.percentage is None:
            raise ValueError("Provide an SGPA or a percentage")
        return self


class ExamResultIn(BaseModel):
    score: float = Field(ge=0, le=100)
    notes: str = Field(default="", max_length=200)


class ReferralOut(BaseModel):
    referral_code: str
    referrals: int
    share_path: str


class UpcomingExamOut(BaseModel):
    subject_id: int
    subject: str
    code: str
    exam_date: date
    days_left: int


ProfileOut.model_rebuild()
