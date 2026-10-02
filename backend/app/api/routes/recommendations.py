from __future__ import annotations

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.auth.dependencies import DbSession, OnboardedStudent
from app.core.errors import NotFoundError
from app.models import Recommendation
from app.models.enums import RecommendationStatus
from app.schemas.prediction import RecommendationOut, RecommendationUpdate

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.get("", response_model=list[RecommendationOut])
def list_recommendations(student: OnboardedStudent, db: DbSession,
                         status: str = Query("active", pattern="^(active|completed|dismissed|all)$")):
    query = select(Recommendation).where(Recommendation.student_id == student.id)
    if status != "all":
        query = query.where(Recommendation.status == RecommendationStatus(status))
    else:
        query = query.where(Recommendation.status != RecommendationStatus.EXPIRED)
    return list(db.scalars(query.order_by(Recommendation.priority, Recommendation.id).limit(100)))


@router.patch("/{rec_id}", response_model=RecommendationOut)
def update(rec_id: int, data: RecommendationUpdate, student: OnboardedStudent, db: DbSession):
    """Mark done / dismiss / restore, and record whether it was helpful (feedback loop)."""
    rec = db.get(Recommendation, rec_id)
    if rec is None or rec.student_id != student.id:
        raise NotFoundError("Recommendation not found.")
    if data.status is not None:
        rec.status = RecommendationStatus(data.status)
    if data.helpful is not None:
        rec.helpful = data.helpful
    db.commit()
    return rec
