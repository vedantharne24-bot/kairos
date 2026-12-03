from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.auth.dependencies import AdminUser, DbSession
from app.ml.registry import registry
from app.core.config import get_settings
from app.integrations.college import sync as college_sync
from app.models import FacultyProfile, IntegrationState, ModelVersion, Prediction, Role, StudentProfile, SyncRun, User
from app.schemas.common import Message, jsonable
from app.schemas.engagement import (
    AdminClassOut,
    AdminFacultyOut,
    ClassSubjectUpdate,
    CurriculumEntryOut,
    FacultyAssignmentIn,
    FacultyAssignmentOut,
    SettingOut,
    SettingsUpdate,
)
from app.services import admin_service, settings_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/settings", response_model=list[SettingOut])
def get_settings_(admin: AdminUser, db: DbSession):
    return settings_service.list_settings(db)


@router.put("/settings", response_model=list[SettingOut])
def update_settings(data: SettingsUpdate, admin: AdminUser, db: DbSession):
    """Update decision thresholds (risk levels, alert rules, recalculation sensitivity, report cadence)."""
    return settings_service.update_settings(db, data.values, admin)


@router.get("/models")
def models(admin: AdminUser, db: DbSession) -> list[dict[str, Any]]:
    registry.sync(db)
    return jsonable([
        {"id": m.id, "version": m.version, "regression_algorithm": m.regression_algorithm,
         "classification_algorithm": m.classification_algorithm, "dataset_version": m.dataset_version,
         "is_synthetic_data": m.is_synthetic_data, "trained_at": m.trained_at, "metrics": m.metrics,
         "is_active": m.is_active}
        for m in db.scalars(select(ModelVersion).order_by(ModelVersion.trained_at.desc()))
    ])


@router.post("/models/{version_id}/activate")
def activate(version_id: int, admin: AdminUser, db: DbSession) -> dict[str, Any]:
    row = registry.activate(db, version_id)
    return {"active": row.version}


@router.get("/overview")
def overview(admin: AdminUser, db: DbSession) -> dict[str, Any]:
    users_by_role = dict(db.execute(select(Role.name, func.count(User.id)).join(User).group_by(Role.name)).all())
    return {
        "users_by_role": {k.value: v for k, v in users_by_role.items()},
        "students_onboarded": db.scalar(select(func.count(StudentProfile.id))
                                        .where(StudentProfile.onboarding_completed_at.is_not(None))),
        "predictions": db.scalar(select(func.count(Prediction.id))),
        "model_loaded": registry.is_loaded,
    }


@router.get("/classes", response_model=list[AdminClassOut])
def classes(admin: AdminUser, db: DbSession):
    """Classes with their curriculum (exam dates, planned lectures) and faculty assignments."""
    return admin_service.list_classes(db)


@router.patch("/class-subjects/{class_subject_id}", response_model=CurriculumEntryOut)
def update_class_subject(class_subject_id: int, data: ClassSubjectUpdate, admin: AdminUser, db: DbSession):
    """Set a subject's exam date / planned lectures for a class (drives countdowns, urgency and plans)."""
    row = admin_service.update_class_subject(db, class_subject_id, data.model_dump(exclude_unset=True))
    return CurriculumEntryOut(id=row.id, subject_id=row.subject_id, code=row.subject.code, name=row.subject.name,
                              exam_date=row.exam_date, planned_lectures=row.planned_lectures,
                              is_elective=row.is_elective)


@router.get("/faculty", response_model=list[AdminFacultyOut])
def faculty(admin: AdminUser, db: DbSession):
    return admin_service.list_faculty(db)


@router.post("/faculty-assignments", response_model=FacultyAssignmentOut, status_code=201)
def assign_faculty(data: FacultyAssignmentIn, admin: AdminUser, db: DbSession):
    """Grant a faculty member access to a class (whole class = mentor; one subject = subject teacher)."""
    return admin_service.assign(db, data.faculty_id, data.class_section_id, data.subject_id)


@router.delete("/faculty-assignments/{assignment_id}", response_model=Message)
def unassign_faculty(assignment_id: int, admin: AdminUser, db: DbSession):
    admin_service.unassign(db, assignment_id)
    return Message(message="Access removed.")


# --- college ERP integration -------------------------------------------------------------------------
class SyncRequest(BaseModel):
    mode: str = Field(default="changes", pattern="^(changes|full)$")


def _integration_view(db) -> dict[str, Any]:
    settings = get_settings()
    lease = db.get(IntegrationState, college_sync.LEASE_KEY)
    runs = db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(25))
    students = db.scalar(select(func.count(StudentProfile.id))) or 0
    linked = db.scalar(select(func.count(StudentProfile.id)).where(StudentProfile.prn.is_not(None))) or 0
    faculty_linked = db.scalar(select(func.count(FacultyProfile.id))
                               .where(FacultyProfile.college_linked_at.is_not(None))) or 0
    return jsonable({
        "enabled": settings.college_enabled, "api_url": settings.college_api_url or None,
        "webhooks": bool(settings.college_webhook_secret), "poll_seconds": settings.college_sync_interval_seconds,
        "cursor": int(college_sync.get_state(db, college_sync.CURSOR_KEY) or 0),
        "last_check": college_sync.get_state(db, college_sync.LAST_CHECK_KEY),
        "running": bool(lease and lease.lease_until),
        "students": {"total": students, "linked": linked}, "faculty_linked": faculty_linked,
        "runs": [{"id": r.id, "kind": r.kind, "trigger": r.trigger, "status": r.status, "events": r.events,
                  "students": r.students, "recalculated": r.recalculated, "message": r.message,
                  "started_at": r.started_at, "finished_at": r.finished_at} for r in runs],
    })


@router.get("/integration")
def integration(admin: AdminUser, db: DbSession) -> dict[str, Any]:
    """College ERP connection status, sync cursor and the recent sync history."""
    return _integration_view(db)


@router.post("/integration/sync")
def integration_sync(data: SyncRequest, admin: AdminUser, db: DbSession) -> dict[str, Any]:
    """Run a sync now: ``changes`` drains the change feed; ``full`` re-imports every linked person."""
    if not get_settings().college_enabled:
        raise college_sync.DomainValidationError("No college system is connected (set COLLEGE_API_URL and COLLEGE_API_KEY).")
    run = (college_sync.full_sync if data.mode == "full" else college_sync.process_changes)(db, "manual")
    return {"result": run.__dict__, "integration": _integration_view(db)}
