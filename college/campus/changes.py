"""Change feed + webhook notifications for integrations.

Every write that an integration cares about appends a :class:`ChangeEvent` in the same transaction.
After the commit, :func:`notify` wakes a background thread that POSTs one signed "changes available"
webhook (bursts — e.g. a teacher saving 36 marks — are coalesced into a single call). Integrations then
pull ``/api/v1/changes`` from their cursor, so a lost webhook only delays an update until their next poll.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import threading
import time

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from campus.config import get_settings
from campus.db import SessionLocal
from campus.models import ChangeEvent, Offering, Student

log = logging.getLogger("campus.changes")

_wake = threading.Event()
_worker: threading.Thread | None = None
_lock = threading.Lock()


def emit(db: Session, kind: str, *, prn: str | None = None, class_code: str | None = None,
         course_code: str | None = None, staff_id: str | None = None) -> None:
    db.add(ChangeEvent(kind=kind, prn=prn, class_code=class_code, course_code=course_code, staff_id=staff_id))


def emit_for_student(db: Session, kind: str, student: Student, offering: Offering | None = None) -> None:
    emit(db, kind, prn=student.prn, class_code=student.class_section.code,
         course_code=offering.course.code if offering else None)


def emit_for_offering(db: Session, kind: str, offering: Offering, students: list[Student] | None = None) -> None:
    """One event per affected student, so consumers can sync exactly the people who changed."""
    if students is None:
        students = [e.student for e in offering.enrollments]
    for student in students:
        emit(db, kind, prn=student.prn, class_code=offering.class_section.code, course_code=offering.course.code)


def signature(secret: str, timestamp: str, body: bytes) -> str:
    digest = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def notify() -> None:
    """Call after committing changes. Non-blocking."""
    settings = get_settings()
    if not settings.kairos_webhook_url or not settings.kairos_webhook_secret:
        return
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name="campus-webhooks", daemon=True)
            _worker.start()
    _wake.set()


def _run() -> None:  # pragma: no cover - background delivery, exercised in manual/integration runs
    while True:
        _wake.wait()
        time.sleep(0.75)  # coalesce bursts of writes into one notification
        _wake.clear()
        try:
            _deliver()
        except Exception:
            log.exception("Webhook delivery crashed")


def _deliver() -> None:  # pragma: no cover
    settings = get_settings()
    with SessionLocal() as db:
        last_id = db.scalar(select(func.max(ChangeEvent.id))) or 0
    body = json.dumps({"event": "changes.available", "last_id": last_id}).encode()
    for attempt in range(3):
        timestamp = str(int(time.time()))
        headers = {"Content-Type": "application/json", "X-Campus-Timestamp": timestamp,
                   "X-Campus-Signature": signature(settings.kairos_webhook_secret, timestamp, body)}
        try:
            response = httpx.post(settings.kairos_webhook_url, content=body, headers=headers, timeout=5)
            if response.status_code < 300:
                log.info("Webhook delivered (last_id=%s)", last_id)
                return
            log.warning("Webhook rejected with %s: %s", response.status_code, response.text[:200])
        except httpx.HTTPError as exc:
            log.warning("Webhook attempt %d failed: %s", attempt + 1, exc)
        time.sleep(2 ** attempt)
    log.error("Webhook not delivered; the integration will pick the changes up on its next poll")
