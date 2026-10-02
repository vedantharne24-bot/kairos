from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from sqlalchemy import func, select

from app.auth.dependencies import AdminUser, DbSession
from app.ml.registry import registry
from app.models import ModelVersion, Prediction, Role, StudentProfile, User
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
