"""Outbound notifications through an outbox table.

Email is delivered over SMTP when ``SMTP_HOST`` is configured. WhatsApp delivery requires a
WhatsApp Business API provider (credentials not included); until one is configured, messages are
recorded with status ``logged`` so the flow is visible and testable end-to-end.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.models import Alert, NotificationOutbox, StudentProfile
from app.models.enums import AlertSeverity, NotificationChannel, NotificationStatus

log = logging.getLogger("kairos.notifications")


def queue_alert_notifications(db: Session, student: StudentProfile, alert: Alert) -> None:
    if alert.severity == AlertSeverity.INFO:
        return
    body = f"{alert.message}\n\nOpen Kairos to see the details and your recommended next steps."
    if student.notify_email:
        db.add(NotificationOutbox(user_id=student.user_id, alert_id=alert.id,
                                  channel=NotificationChannel.EMAIL, recipient=student.user.email,
                                  subject=f"Kairos early warning: {alert.title}", body=body))
    if student.notify_whatsapp and student.phone:
        db.add(NotificationOutbox(user_id=student.user_id, alert_id=alert.id, channel=NotificationChannel.WHATSAPP,
                                  recipient=student.phone, subject=alert.title, body=f"⚠️ {alert.title}\n{alert.message}"))


def deliver_pending(db: Session, limit: int = 50) -> int:
    settings = get_settings()
    pending = list(db.scalars(
        select(NotificationOutbox).where(NotificationOutbox.status == NotificationStatus.PENDING)
        .order_by(NotificationOutbox.id).limit(limit)
    ))
    for message in pending:
        if message.channel == NotificationChannel.EMAIL and settings.smtp_host:
            try:
                email = EmailMessage()
                email["From"], email["To"], email["Subject"] = settings.smtp_from, message.recipient, message.subject
                email.set_content(message.body)
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                    smtp.starttls()
                    if settings.smtp_user:
                        smtp.login(settings.smtp_user, settings.smtp_password)
                    smtp.send_message(email)
                message.status, message.sent_at = NotificationStatus.SENT, utcnow()
            except (OSError, smtplib.SMTPException) as exc:
                log.warning("Email delivery failed for outbox %s: %s", message.id, exc)
                message.status, message.error = NotificationStatus.FAILED, str(exc)[:500]
        else:
            message.status = NotificationStatus.LOGGED
            log.info("[%s -> %s] %s", message.channel.value, message.recipient, message.subject)
    db.commit()
    return len(pending)
