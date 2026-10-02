from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Query
from sqlalchemy import func, select, update

from app.auth.dependencies import DbSession, OnboardedStudent
from app.core.errors import NotFoundError
from app.core.time import utcnow
from app.models import Alert, NotificationOutbox
from app.models.enums import AlertSeverity
from app.schemas.common import Message
from app.schemas.engagement import AlertCountOut, AlertOut

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertOut])
def list_alerts(student: OnboardedStudent, db: DbSession, unread_only: bool = False,
                limit: int = Query(50, ge=1, le=200)):
    query = select(Alert).where(Alert.student_id == student.id)
    if unread_only:
        query = query.where(Alert.is_read.is_(False))
    alerts = list(db.scalars(query.order_by(Alert.created_at.desc()).limit(limit)))
    channels: dict[int, list[str]] = defaultdict(list)
    for alert_id, channel, status in db.execute(
        select(NotificationOutbox.alert_id, NotificationOutbox.channel, NotificationOutbox.status)
        .where(NotificationOutbox.alert_id.in_([a.id for a in alerts] or [0]))
    ):
        channels[alert_id].append(f"{channel.value}:{status.value}")
    for alert in alerts:
        alert.channels = channels.get(alert.id, [])
    return alerts


@router.get("/count", response_model=AlertCountOut)
def count(student: OnboardedStudent, db: DbSession):
    unread = db.scalar(select(func.count(Alert.id)).where(Alert.student_id == student.id, Alert.is_read.is_(False)))
    critical = db.scalar(select(func.count(Alert.id)).where(Alert.student_id == student.id, Alert.is_read.is_(False),
                                                            Alert.severity == AlertSeverity.CRITICAL))
    return AlertCountOut(unread=unread or 0, critical_unread=critical or 0)


@router.patch("/{alert_id}/read", response_model=AlertOut)
def mark_read(alert_id: int, student: OnboardedStudent, db: DbSession, read: bool = True):
    alert = db.get(Alert, alert_id)
    if alert is None or alert.student_id != student.id:
        raise NotFoundError("Alert not found.")
    alert.is_read, alert.read_at = read, utcnow() if read else None
    db.commit()
    return alert


@router.post("/read-all", response_model=Message)
def read_all(student: OnboardedStudent, db: DbSession):
    db.execute(update(Alert).where(Alert.student_id == student.id, Alert.is_read.is_(False))
               .values(is_read=True, read_at=utcnow()))
    db.commit()
    return Message(message="All alerts marked as read.")
