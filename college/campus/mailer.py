"""Outgoing email. Every message is stored; with SMTP configured it is also delivered."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from campus.config import get_settings
from campus.models import OutboxEmail

log = logging.getLogger("campus.mail")


def send_email(db: Session, to: str, subject: str, body: str) -> OutboxEmail:
    settings = get_settings()
    record = OutboxEmail(to_address=to, subject=subject, body=body)
    db.add(record)
    if settings.smtp_host:
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = settings.smtp_from, to, subject
        message.set_content(body)
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
                smtp.starttls()
                if settings.smtp_user:
                    smtp.login(settings.smtp_user, settings.smtp_password)
                smtp.send_message(message)
            record.delivered = True
        except (OSError, smtplib.SMTPException):
            log.exception("Email delivery to %s failed", to)
    else:
        log.info("Email to %s kept in the development mailbox: %s", to, subject)
    return record
