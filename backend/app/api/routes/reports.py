from __future__ import annotations

from fastapi import APIRouter, Response

from app.auth.dependencies import CurrentFaculty, DbSession, OnboardedStudent
from app.analytics import faculty as analytics
from app.reports import pdf, weekly
from app.schemas.common import jsonable
from app.schemas.engagement import ReportOut, ReportSummaryOut
from app.services.settings_service import get_thresholds

router = APIRouter(prefix="/reports", tags=["reports"])


def _pdf_response(content: bytes, filename: str) -> Response:
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/weekly", response_model=list[ReportSummaryOut])
def list_weekly(student: OnboardedStudent, db: DbSession):
    return [
        ReportSummaryOut(id=r.id, week_start=r.week_start, week_end=r.week_end, generated_at=r.generated_at,
                         overall_score=r.content.get("prediction", {}).get("overall_score"),
                         change=r.content.get("prediction", {}).get("change"),
                         risk_level=r.content.get("prediction", {}).get("risk_level"))
        for r in weekly.list_reports(db, student.id)
    ]


@router.post("/weekly/generate", response_model=ReportOut, status_code=201)
def generate_weekly(student: OnboardedStudent, db: DbSession):
    """Generate (or refresh) the report for the current week from live data."""
    report = weekly.generate(db, student)
    return ReportOut(id=report.id, week_start=report.week_start, week_end=report.week_end,
                     generated_at=report.generated_at, content=report.content)


@router.get("/weekly/{report_id}", response_model=ReportOut)
def get_weekly(report_id: int, student: OnboardedStudent, db: DbSession):
    report = weekly.get_report(db, student.id, report_id)
    return ReportOut(id=report.id, week_start=report.week_start, week_end=report.week_end,
                     generated_at=report.generated_at, content=report.content)


@router.get("/weekly/{report_id}/pdf", response_class=Response)
def weekly_pdf(report_id: int, student: OnboardedStudent, db: DbSession):
    report = weekly.get_report(db, student.id, report_id)
    data = pdf.weekly_report_pdf(student.user.full_name, report.content)
    return _pdf_response(data, f"kairos-report-{report.week_start.isoformat()}.pdf")


@router.get("/class/{class_id}")
def class_report(class_id: int, faculty: CurrentFaculty, db: DbSession):
    cls = analytics.class_for_faculty(db, faculty, class_id)
    return jsonable(analytics.class_report(db, cls, get_thresholds(db)))


@router.get("/class/{class_id}/pdf", response_class=Response)
def class_report_pdf(class_id: int, faculty: CurrentFaculty, db: DbSession):
    cls = analytics.class_for_faculty(db, faculty, class_id)
    content = jsonable(analytics.class_report(db, cls, get_thresholds(db)))
    return _pdf_response(pdf.class_report_pdf(content), f"kairos-class-{cls.code}.pdf")
