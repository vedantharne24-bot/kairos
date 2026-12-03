"""Demo seed when a college ERP is connected (the college is the source of truth).

Nothing academic is generated here. The curriculum, class lists, lecture attendance, marks, assignments
and results are imported from the college's integration API, exactly as for a real student who links
their PRN. Only what a college cannot know is simulated on the Kairos side: personal study sessions,
some topic self-ratings and study preferences. Predictions are then replayed week by week with the real
pipeline, so dashboards, trends, alerts and reports come from genuine model output.

Run the college ERP's own seed first (``python -m campus.cli seed`` in ``college/``). "Rohan Patil" is
deliberately not given a Kairos account, so linking a college record by name + PRN can be demonstrated.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, time, timedelta
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.integrations.college import importer
from app.integrations.college.client import CollegeClient, get_client
from app.integrations.college.sync import advance_cursor_to_latest, sync_faculty
from app.ml.feature_builder import build_contexts
from app.models import FacultyProfile, StudentProfile, StudyRecord, TopicRating
from app.models.enums import RoleName, StudySource
from app.seed.demo import SEMESTER_WEEKS, DemoSeeder, SimStudent
from app.services.auth_service import get_role

log = logging.getLogger("kairos.seed")

NOT_ON_KAIROS = {"rohan.patil@student.example.com"}


class CollegeDemoSeeder(DemoSeeder):
    def __init__(self, db: Session, client: CollegeClient | None = None):
        super().__init__(db)
        self.client = client or get_client()

    # --- people ------------------------------------------------------------------------------------
    def create_reference_data(self) -> None:
        for role in RoleName:
            get_role(self.db, role)
        importer.apply_catalog(self.db, self.client.catalog())
        self.db.commit()

    def create_staff(self) -> None:
        admin = self.curriculum["admin"]
        self._user(admin["email"], admin["full_name"], RoleName.ADMIN)
        linked_at = datetime.combine(self.semester_start + timedelta(days=12), time(9, 5))
        for spec in self.curriculum["faculty"]:
            user = self._user(spec["email"], spec["full_name"], RoleName.FACULTY)
            profile = FacultyProfile(user_id=user.id, employee_code=spec["employee_code"], department=spec["department"],
                                     designation=spec["designation"], college_linked_at=linked_at)
            self.db.add(profile)
            self.db.commit()
            sync_faculty(self.db, profile, self.client)  # access follows the college timetable

    def link_student(self, entry: dict[str, Any], sim: SimStudent | None) -> StudentProfile:
        user = self._user(entry["email"], entry["full_name"], RoleName.STUDENT)
        rng = self.rng
        student = StudentProfile(
            user_id=user.id, prn=entry["prn"], target_score=sim.target_score if sim else int(rng.choice([65, 70, 75, 80, 85])),
            weekly_study_hours_available=sim.weekly_hours_available if sim else float(rng.choice([10, 12, 14, 16, 18, 20])),
            session_minutes=60, share_with_faculty=True, notify_email=True, onboarding_step=5,
            college_linked_at=datetime.combine(self.semester_start + timedelta(days=13), time(10)),
            onboarding_completed_at=datetime.combine(self.semester_start + timedelta(days=13), time(10, 5)),
        )
        self.db.add(student)
        self.db.flush()
        record, coursework = self.client.student(entry["prn"]), self.client.coursework(entry["prn"])
        importer.apply_student(self.db, student, record, coursework, self.today)
        student.college_synced_at = utcnow()
        self.db.flush()
        self.db.refresh(student)
        self.write_habits(student, sim)
        self.db.commit()
        return student

    # --- what only the student knows: study sessions, self-ratings ------------------------------------
    def write_habits(self, student: StudentProfile, sim: SimStudent | None) -> None:
        rng = self.rng
        contexts = {c.subject.code: c for c in build_contexts(self.db, student, self.today)}
        logger = True if sim else rng.random() < 0.6
        rates = True if sim else rng.random() < 0.3
        for code, ctx in contexts.items():
            enrolment = ctx.student_subject
            if sim and code in sim.plans:
                hours = sim.plans[code].hours
            else:
                f = ctx.features
                engagement = ((f.get("attendance_pct") or 80) - 80) / 10 + ((f.get("assignment_completion_pct") or 75) - 75) / 25
                z = float(np.clip(engagement, -2, 2))
                hours = [math.exp(1.0 + 0.3 * z + rng.normal(0, 0.25)) * (1.25 if w >= SEMESTER_WEEKS - 2 else 1.0)
                         for w in range(SEMESTER_WEEKS)]
            enrolment.self_reported_weekly_hours = round(float(np.mean(hours[:4])) * 2) / 2
            if logger:
                for week in range(SEMESTER_WEEKS):
                    sessions = int(rng.integers(2, 5))
                    minutes = max(15, int(hours[week] * 60 / sessions / 5) * 5)
                    for d in sorted(rng.choice(7, size=sessions, replace=False)):
                        day = self.week_day(week, int(d))
                        if day <= self.today:
                            self.db.add(StudyRecord(student_subject_id=enrolment.id, studied_on=day, minutes=minutes,
                                                    source=StudySource.MANUAL))
            if rates:
                existing = {r.topic_id: r for r in self.db.query(TopicRating).filter_by(student_id=student.id)}
                wanted = (sim.topic_confidence.get(code, {}) if sim else
                          {t.name: int(np.clip(round(3 + ((ctx.features.get("internal_pct") or 60) - 60) / 15
                                                     + rng.normal(0, 0.9)), 1, 5)) for t in ctx.subject.topics})
                for topic in ctx.subject.topics:
                    if topic.name not in wanted:
                        continue
                    rating = existing.get(topic.id)
                    if rating is None:
                        self.db.add(TopicRating(student_id=student.id, topic_id=topic.id, confidence=wanted[topic.name],
                                                source="self"))
                    else:
                        rating.confidence, rating.source = wanted[topic.name], "self"

    # --- entry point ---------------------------------------------------------------------------------
    def run(self) -> dict[str, Any]:
        for name in ("kairos.notifications", "kairos.predictions", "httpx"):
            logging.getLogger(name).setLevel(logging.WARNING)
        self.create_reference_data()
        self.create_staff()
        priya = self.priya()
        roster = self.client.roster()
        students: list[StudentProfile] = []
        for entry in roster:
            if entry["email"] in NOT_ON_KAIROS:
                continue
            is_priya = entry["email"] == priya.email
            student = self.link_student(entry, priya if is_priya else None)
            if is_priya:
                students.insert(0, student)
            else:
                students.append(student)
            if len(students) % 25 == 0:
                log.info("  imported %d students from the college", len(students))
        for i, student in enumerate(students):
            self.replay_predictions(student, explain_latest=False, include_last=(i != 0))
            if (i + 1) % 20 == 0:
                log.info("  replayed %d/%d students", i + 1, len(students))
        for i, student in enumerate(students):
            self.db.refresh(student)
            if i == 0:
                self.seed_priya_plans(student)
            else:
                self.seed_plans(student)
            self.seed_reports(student, weeks=6 if i == 0 else 2)
        self.mark_old_alerts_read()
        cursor = advance_cursor_to_latest(self.db, self.client)
        waiting = [e for e in roster if e["email"] in NOT_ON_KAIROS]
        return {"students": len(students), "not_on_kairos": [f"{e['full_name']} (PRN {e['prn']})" for e in waiting],
                "source": self.client.base_url, "change_cursor": cursor,
                "semester_start": self.semester_start.isoformat()}


def seed(db: Session) -> dict[str, Any]:
    return CollegeDemoSeeder(db).run()
