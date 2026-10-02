"""PDF rendering for student weekly reports and faculty class reports (ReportLab)."""

from __future__ import annotations

from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INK = colors.HexColor("#14161A")
MUTED = colors.HexColor("#5C6068")
LINE = colors.HexColor("#D9D6CC")
SIGNAL = colors.HexColor("#5B7A00")
RISK = {"low": colors.HexColor("#2F7D32"), "medium": colors.HexColor("#B26A00"), "high": colors.HexColor("#C62828")}

_styles = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_styles["Heading1"], fontName="Helvetica-Bold", fontSize=20, textColor=INK, spaceAfter=2)
H2 = ParagraphStyle("h2", parent=_styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, textColor=INK,
                    spaceBefore=10, spaceAfter=4)
BODY = ParagraphStyle("body", parent=_styles["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=INK)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10, textColor=MUTED, alignment=TA_LEFT)
EYEBROW = ParagraphStyle("eyebrow", parent=SMALL, fontName="Helvetica-Bold", textColor=SIGNAL)


def _fmt(value: Any, suffix: str = "", digits: int = 0) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}{suffix}"


def _table(rows: list[list[Any]], widths: list[float], risk_col: int | None = None) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1)
    style = [
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
        ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, INK),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if risk_col is not None:
        for i, row in enumerate(rows[1:], start=1):
            colour = RISK.get(str(row[risk_col]).lower())
            if colour:
                style.append(("TEXTCOLOR", (risk_col, i), (risk_col, i), colour))
    table.setStyle(TableStyle(style))
    return table


def _document(buffer: BytesIO, title: str) -> SimpleDocTemplate:
    return SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                             bottomMargin=16 * mm, title=title, author="Kairos")


def weekly_report_pdf(student_name: str, content: dict[str, Any]) -> bytes:
    buffer = BytesIO()
    period, pred = content["period"], content["prediction"]
    doc = _document(buffer, f"Kairos weekly report {period['start']}")
    story: list[Any] = [
        Paragraph("KAIROS · WEEKLY PERFORMANCE REPORT", EYEBROW),
        Paragraph(student_name, H1),
        Paragraph(f"Week of {period['start']} to {period['end']}", SMALL),
        Spacer(1, 8),
    ]
    change = pred.get("change")
    summary = [
        ["Predicted overall", "Likely range", "Pass all subjects", "Risk", "Change vs last week"],
        [f"{pred['overall_score']:.0f}/100", f"{pred['interval_low']:.0f}–{pred['interval_high']:.0f}",
         f"{pred['pass_probability']:.0%}", pred["risk_level"].upper(),
         "—" if change is None else f"{change:+.1f} marks"],
    ]
    story.append(_table(summary, [34 * mm] * 5, risk_col=3))
    story.append(Paragraph("Highlights", H2))
    for line in content["highlights"]:
        story.append(Paragraph(f"• {line}", BODY))
    story.append(Paragraph("Subjects", H2))
    rows = [["Subject", "Predicted", "Change", "Risk", "Attendance", "Internal", "Assignments", "Study h/wk"]]
    for s in content["subjects"]:
        rows.append([Paragraph(s["name"], BODY), _fmt(s["predicted_score"]),
                     "—" if s["change"] is None else f"{s['change']:+.1f}", s["risk_level"].upper(),
                     _fmt(s["attendance_pct"], "%"), _fmt(s["internal_pct"], "%"),
                     _fmt(s["assignment_completion_pct"], "%"), _fmt(s["study_hours_per_week"], "", 1)])
    story.append(_table(rows, [48 * mm, 17 * mm, 15 * mm, 16 * mm, 20 * mm, 17 * mm, 21 * mm, 18 * mm], risk_col=3))
    study = content["study"]
    story.append(Paragraph("Study activity", H2))
    story.append(Paragraph(
        f"Logged this week: {study['logged_minutes'] // 60} h {study['logged_minutes'] % 60} min. "
        + (f"Study plan completion: {study['plan_completion_pct']:.0f}%." if study["plan_completion_pct"] is not None
           else "No study plan scheduled this week."), BODY))
    if content["recommendations"]:
        story.append(Paragraph("Your next best actions", H2))
        for i, r in enumerate(content["recommendations"], start=1):
            impact = f" (model estimate +{r['estimated_impact']:.1f} marks)" if r.get("estimated_impact") else ""
            story.append(Paragraph(f"{i}. {r['title']}{impact}", BODY))
    story.append(Spacer(1, 12))
    story.append(Paragraph(content["disclaimer"], SMALL))
    doc.build(story)
    return buffer.getvalue()


def class_report_pdf(content: dict[str, Any]) -> bytes:
    buffer = BytesIO()
    cls, ov = content["class"], content["overview"]
    doc = _document(buffer, f"Kairos class report {cls['code']}")
    story: list[Any] = [
        Paragraph("KAIROS · CLASS PERFORMANCE REPORT", EYEBROW),
        Paragraph(f"{cls['name']} ({cls['code']})", H1),
        Paragraph(f"Semester {cls['semester']} · {cls['academic_year']} · generated {content['generated_at'][:16]} UTC", SMALL),
        Spacer(1, 8),
    ]
    dist = ov["risk_distribution"]
    story.append(_table([
        ["Students", "With prediction", "Avg predicted", "Avg attendance", "Avg assignments", "Low / Med / High"],
        [ov["total_students"], ov["students_with_prediction"], _fmt(ov["average_predicted_score"], "", 1),
         _fmt(ov["average_attendance"], "%"), _fmt(ov["average_assignment_completion"], "%"),
         f"{dist['low']} / {dist['medium']} / {dist['high']}"],
    ], [26 * mm, 28 * mm, 28 * mm, 28 * mm, 30 * mm, 32 * mm]))
    story.append(Paragraph("Subject analytics (weakest first)", H2))
    rows = [["Subject", "Avg predicted", "Avg attendance", "Avg internal", "High-risk students"]]
    for s in content["subjects"]:
        rows.append([Paragraph(s["name"], BODY), _fmt(s["average_predicted_score"], "", 1), _fmt(s["average_attendance"], "%"),
                     _fmt(s["average_internal"], "%"), s["risk_distribution"]["high"]])
    story.append(_table(rows, [62 * mm, 26 * mm, 28 * mm, 26 * mm, 30 * mm]))
    story.append(Paragraph(f"Students requiring attention: {content['attention_count']}", H2))
    story.append(Paragraph("Individual names are available in the Kairos dashboard to authorised faculty only and are "
                           "intentionally omitted from this printable summary.", SMALL))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Predictions are AI-generated estimates from available academic data and are not guaranteed "
                           "outcomes.", SMALL))
    doc.build(story)
    return buffer.getvalue()
