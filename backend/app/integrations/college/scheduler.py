"""Background poller for the college change feed (the safety net behind webhooks)."""

from __future__ import annotations

import asyncio
import logging

from app.db.session import SessionLocal
from app.integrations.college.sync import process_changes

log = logging.getLogger("kairos.college")


def run_once(trigger: str) -> None:
    with SessionLocal() as db:
        result = process_changes(db, trigger)
    if result.events:
        log.info("College sync (%s): %d changes, %d students updated, %d predictions recalculated",
                 trigger, result.events, result.students, result.recalculated)


async def poll_forever(interval_seconds: int) -> None:
    await asyncio.sleep(min(10, interval_seconds))  # let the app finish starting
    while True:
        try:
            await asyncio.to_thread(run_once, "schedule")
        except Exception:  # never let the poller die; errors are recorded per run
            log.exception("College poll failed")
        await asyncio.sleep(interval_seconds)
