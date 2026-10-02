from __future__ import annotations

from enum import StrEnum


class RoleName(StrEnum):
    STUDENT = "student"
    FACULTY = "faculty"
    ADMIN = "admin"


class SubjectCategory(StrEnum):
    THEORY = "theory"
    PROGRAMMING = "programming"
    MATHEMATICAL = "mathematical"


class FacultyRole(StrEnum):
    MENTOR = "mentor"
    SUBJECT_TEACHER = "subject_teacher"


class AssessmentComponent(StrEnum):
    UNIT_TEST = "unit_test"
    MID_SEM = "mid_sem"
    QUIZ = "quiz"
    LAB = "lab"
    OTHER = "other"


class StudySource(StrEnum):
    MANUAL = "manual"
    PLAN_TASK = "plan_task"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @property
    def rank(self) -> int:
        return {"low": 0, "medium": 1, "high": 2}[self.value]


class Reliability(StrEnum):
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"


class PredictionTrigger(StrEnum):
    ONBOARDING = "onboarding"
    MANUAL = "manual"
    DATA_CHANGE = "data_change"
    SCHEDULED = "scheduled"
    SEED = "seed"


class RecommendationStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    DISMISSED = "dismissed"
    EXPIRED = "expired"


class PlanStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class TaskType(StrEnum):
    LEARN = "learn"
    REVISE = "revise"
    PRACTICE = "practice"
    MOCK_TEST = "mock_test"
    ASSIGNMENT = "assignment"
    CUSTOM = "custom"


class TaskStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class AlertSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return {"info": 0, "warning": 1, "critical": 2}[self.value]


class NotificationChannel(StrEnum):
    EMAIL = "email"
    WHATSAPP = "whatsapp"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    LOGGED = "logged"  # no delivery provider configured (development)
    FAILED = "failed"
