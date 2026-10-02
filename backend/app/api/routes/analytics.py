"""Faculty analytics (role: faculty, scoped to assigned classes)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query, Request

from app.analytics import faculty as svc
from app.auth.dependencies import CurrentFaculty, DbSession
from app.models.enums import RiskLevel
from app.schemas.common import jsonable
from app.services.settings_service import get_thresholds

router = APIRouter(prefix="/analytics/faculty", tags=["analytics"])

RiskFilter = Query(None, pattern="^(low|medium|high)$")


def _risk(value: str | None) -> RiskLevel | None:
    return RiskLevel(value) if value else None


@router.get("/classes")
def classes(faculty: CurrentFaculty, db: DbSession) -> list[dict[str, Any]]:
    return svc.assigned_classes(db, faculty)


@router.get("/classes/{class_id}/overview")
def overview(class_id: int, faculty: CurrentFaculty, db: DbSession, subject_id: int | None = None,
             risk: str | None = RiskFilter) -> dict[str, Any]:
    cls = svc.class_for_faculty(db, faculty, class_id)
    return jsonable(svc.overview(db, cls, subject_id, _risk(risk)))


@router.get("/classes/{class_id}/subjects")
def subjects(class_id: int, faculty: CurrentFaculty, db: DbSession, risk: str | None = RiskFilter) -> list[dict[str, Any]]:
    cls = svc.class_for_faculty(db, faculty, class_id)
    return jsonable(svc.subjects(db, cls, _risk(risk)))


@router.get("/classes/{class_id}/trends")
def trends(class_id: int, faculty: CurrentFaculty, db: DbSession, weeks: int = Query(8, ge=2, le=26),
           subject_id: int | None = None) -> list[dict[str, Any]]:
    cls = svc.class_for_faculty(db, faculty, class_id)
    return svc.trends(db, cls, weeks, subject_id)


@router.get("/classes/{class_id}/attention")
def attention(class_id: int, faculty: CurrentFaculty, db: DbSession, subject_id: int | None = None,
              risk: str | None = RiskFilter, page: int = Query(1, ge=1),
              page_size: int = Query(20, ge=1, le=100),
              q: str | None = Query(None, max_length=60, description="Filter by name or roll number")) -> dict[str, Any]:
    """Students requiring attention, with the reasons they were flagged (minimal personal data)."""
    cls = svc.class_for_faculty(db, faculty, class_id)
    return jsonable(svc.attention_list(db, cls, get_thresholds(db), subject_id, _risk(risk), page, page_size, q))


@router.get("/classes/{class_id}/distribution")
def distribution(class_id: int, faculty: CurrentFaculty, db: DbSession,
                 subject_id: int | None = None) -> list[dict[str, Any]]:
    """Anonymised attendance vs predicted score points."""
    cls = svc.class_for_faculty(db, faculty, class_id)
    return svc.distribution(db, cls, subject_id)


@router.get("/students/{student_id}")
def student_detail(student_id: int, request: Request, faculty: CurrentFaculty, db: DbSession) -> dict[str, Any]:
    """Consent-gated, audited drill-down for one student in an assigned class."""
    ip = request.client.host if request.client else ""
    return jsonable(svc.student_detail(db, faculty, student_id, ip))
