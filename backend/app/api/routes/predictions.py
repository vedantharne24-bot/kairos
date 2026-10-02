from __future__ import annotations

from fastapi import APIRouter, Query, status

from app.auth.dependencies import DbSession, OnboardedStudent
from app.core.errors import NotFoundError
from app.models.enums import PredictionTrigger
from app.schemas.prediction import HistoryPointOut, PredictionOut, WhatIfIn, WhatIfOut
from app.services import prediction_service as svc

router = APIRouter(prefix="/predictions", tags=["predictions"])


@router.post("", response_model=PredictionOut, status_code=status.HTTP_201_CREATED)
def recalculate(student: OnboardedStudent, db: DbSession):
    """Run the model on the student's current data and store a new prediction."""
    prediction = svc.run_prediction(db, student, PredictionTrigger.MANUAL)
    return svc.prediction_detail(db, student, prediction)


@router.get("/latest", response_model=PredictionOut)
def latest(student: OnboardedStudent, db: DbSession):
    prediction = svc.latest_prediction(db, student.id)
    if prediction is None:
        raise NotFoundError("No prediction yet. Add your academic data to generate your first prediction.")
    return svc.prediction_detail(db, student, prediction)


@router.get("/history", response_model=list[HistoryPointOut])
def history(student: OnboardedStudent, db: DbSession, limit: int = Query(30, ge=1, le=100)):
    return svc.prediction_history(db, student.id, limit)


@router.post("/what-if", response_model=WhatIfOut)
def what_if(data: WhatIfIn, student: OnboardedStudent, db: DbSession):
    """Simulate changes to actionable inputs for one subject. Nothing is stored."""
    return svc.what_if(db, student, data.subject_id, data.changes())


@router.get("/{prediction_id}", response_model=PredictionOut)
def get_one(prediction_id: int, student: OnboardedStudent, db: DbSession):
    return svc.prediction_detail(db, student, svc.get_prediction(db, student.id, prediction_id))
