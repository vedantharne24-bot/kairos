"""Import every model so SQLAlchemy's registry (and Alembic) sees the full schema."""

from app.models.academic import (
    AcademicRecord,
    AssignmentRecord,
    AttendanceRecord,
    ClassSection,
    ClassSubject,
    ExamResult,
    Institution,
    PreviousPerformance,
    StudentSubject,
    StudyRecord,
    Subject,
    Topic,
    TopicRating,
)
from app.models.engagement import AccessLog, Achievement, Alert, AppSetting, NotificationOutbox, WeeklyReport
from app.models.identity import FacultyClass, FacultyProfile, RefreshToken, Role, StudentProfile, User
from app.models.integration import IntegrationState, SyncRun
from app.models.planning import Recommendation, StudyPlan, StudyPlanTask
from app.models.prediction import ModelVersion, Prediction, PredictionExplanation, SubjectPrediction

__all__ = [
    "AcademicRecord", "AccessLog", "Achievement", "Alert", "AppSetting", "AssignmentRecord", "AttendanceRecord",
    "ClassSection", "ClassSubject", "ExamResult", "FacultyClass", "FacultyProfile", "Institution", "IntegrationState",
    "ModelVersion",
    "NotificationOutbox", "Prediction", "PredictionExplanation", "PreviousPerformance", "Recommendation",
    "RefreshToken", "Role", "StudentProfile", "StudentSubject", "StudyPlan", "StudyPlanTask", "StudyRecord",
    "Subject", "SubjectPrediction", "SyncRun", "Topic", "TopicRating", "User", "WeeklyReport",
]
