from fastapi import APIRouter

from app.api.routes import (
    academic_data,
    admin,
    alerts,
    analytics,
    auth,
    college,
    college_signup,
    meta,
    ml,
    predictions,
    recommendations,
    reports,
    students,
    study_plans,
)

api_router = APIRouter()
for module in (auth, meta, students, academic_data, predictions, recommendations, study_plans, alerts, reports,
               analytics, ml, admin, college, college_signup):
    api_router.include_router(module.router)
