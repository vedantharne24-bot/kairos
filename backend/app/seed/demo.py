"""Development / demo seed.

Creates a fictional institution, curriculum, faculty, an admin and ~100 fictional students, then
replays a 10-week semester week by week: attendance, assignments, internal tests, lab marks and
study logs are written with their real dates, and the REAL prediction pipeline is run at the end
of each week (``as_of`` = that week). Dashboards, trends, alerts and reports therefore come from
genuine model output — nothing on screen is hard-coded.

The student "Priya Sharma" follows a hand-specified storyline taken from the persona: generally
improving, strong in DBMS and HCI, but slipping in Operating Systems (falling attendance, pending
assignments, a weaker second unit test and less study time) so the early-warning flow is visible.

All names are fictional. Random choices use a fixed seed, so every run produces the same data
(relative to the seeding date).
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

import numpy as np
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password
from app.core.config import PROJECT_ROOT, get_settings
from app.core.time import local_today, week_start
from app.models import (
    AcademicRecord,
    Alert,
    AssignmentRecord,
    AttendanceRecord,
    ClassSection,
    ClassSubject,
    FacultyClass,
    FacultyProfile,
    Institution,
    PreviousPerformance,
    StudentProfile,
    StudentSubject,
    StudyRecord,
    Subject,
    Topic,
    TopicRating,
    User,
)
from app.models.enums import (
    AssessmentComponent,
    FacultyRole,
    PredictionTrigger,
    RoleName,
    StudySource,
    SubjectCategory,
    TaskStatus,
)
from app.reports import weekly
from app.services import plan_service, prediction_service
from app.services.auth_service import get_role, new_referral_code

log = logging.getLogger("kairos.seed")

SEED_DIR = PROJECT_ROOT / "database" / "seed"
SEMESTER_WEEKS = 10
FIRST_PREDICTION_WEEK = 3  # after the first unit test
UT_WEEKS = (3, 7)
LAB_WEEKS = (4, 8)
ASSIGNMENT_WEEKS = (1, 2, 4, 5, 7, 8)
RANDOM_SEED = 2026


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _load(name: str) -> dict[str, Any]:
    return json.loads((SEED_DIR / name).read_text(encoding="utf-8"))


@dataclass
class SubjectPlan:
    """Per-subject behaviour for one simulated student."""
    aptitude: float
    attendance: list[float]  # weekly attendance probability
    hours: list[float]  # weekly study hours
    complete_prob: list[float]  # weekly assignment completion probability
    ut_pct: list[float] | None = None  # fixed unit test percentages (Priya)
    lab_pct: list[float] | None = None
    skip_assignments: set[int] = field(default_factory=set)  # assignment indices never completed


@dataclass
class SimStudent:
    full_name: str
    email: str
    roll: str
    class_code: str
    ability: float
    diligence: float
    logger: bool
    take_elective: bool
    previous_pct: float
    previous_as_sgpa: bool
    rates_topics: bool
    plans: dict[str, SubjectPlan] = field(default_factory=dict)
    prerequisites: dict[str, float | None] = field(default_factory=dict)
    topic_confidence: dict[str, dict[str, int]] = field(default_factory=dict)
    target_score: int = 75
    weekly_hours_available: float = 14


class DemoSeeder:
    def __init__(self, db: Session, today: date | None = None):
        settings = get_settings()
        if not settings.seed_demo_password:
            raise RuntimeError("Set SEED_DEMO_PASSWORD in backend/.env before seeding (see README: Demo accounts).")
        self.db = db
        self.today = today or local_today()
        self.semester_start = week_start(self.today) - timedelta(weeks=SEMESTER_WEEKS - 1)
        self.rng = np.random.default_rng(RANDOM_SEED)
        self.password_hash = hash_password(settings.seed_demo_password)  # one hash: all demo accounts share it
        self.curriculum = _load("curriculum.json")
        self.names = _load("names.json")
        self.subjects: dict[str, Subject] = {}
        self.classes: dict[str, ClassSection] = {}
        self.class_subjects: dict[tuple[str, str], ClassSubject] = {}

    # --- calendar helpers ---------------------------------------------------------------------
    def week_day(self, week: int, weekday: int) -> date:
        return self.semester_start + timedelta(weeks=week, days=weekday)

    def snapshot_day(self, week: int) -> date:
        return min(self.week_day(week, 4), self.today)

    # --- reference data -------------------------------------------------------------------------
    def create_reference_data(self) -> None:
        for role in RoleName:
            get_role(self.db, role)
        inst = self.curriculum["institution"]
        institution = Institution(code=inst["code"], name=inst["name"], city=inst["city"])
        self.db.add(institution)
        for spec in self.curriculum["subjects"]:
            subject = Subject(code=spec["code"], name=spec["name"], category=SubjectCategory(spec["category"]),
                              credits=spec["credits"], has_lab=spec["has_lab"], internal_max=30,
                              lab_max=spec["lab_max"], lectures_per_week=spec["lectures_per_week"],
                              description=spec["description"])
            subject.topics = [Topic(unit_no=i + 1, name=name, weightage_pct=weight, position=i)
                              for i, (name, weight) in enumerate(spec["topics"])]
            self.db.add(subject)
            self.subjects[spec["code"]] = subject
        self.db.flush()
        for spec in self.curriculum["classes"]:
            cls = ClassSection(institution_id=institution.id, code=spec["code"], name=spec["name"],
                               program=spec["program"], year_of_study=spec["year_of_study"],
                               semester=spec["semester"], academic_year=self.curriculum["academic_year"])
            self.db.add(cls)
            self.db.flush()
            self.classes[spec["code"]] = cls
            for code, elective, exam_offset in spec["subjects"]:
                subject = self.subjects[code]
                cs = ClassSubject(class_section_id=cls.id, subject_id=subject.id, is_elective=elective,
                                  exam_date=self.today + timedelta(days=exam_offset),
                                  planned_lectures=subject.lectures_per_week * 13)
                self.db.add(cs)
                self.class_subjects[(spec["code"], code)] = cs
        self.db.flush()

    def _user(self, email: str, full_name: str, role: RoleName) -> User:
        user = User(email=email, password_hash=self.password_hash, full_name=full_name,
                    role=get_role(self.db, role), referral_code=new_referral_code(self.db),
                    created_at=datetime.combine(self.semester_start + timedelta(days=12), time(9)))
        self.db.add(user)
        self.db.flush()
        return user

    def create_staff(self) -> None:
        admin = self.curriculum["admin"]
        self._user(admin["email"], admin["full_name"], RoleName.ADMIN)
        for spec in self.curriculum["faculty"]:
            user = self._user(spec["email"], spec["full_name"], RoleName.FACULTY)
            profile = FacultyProfile(user_id=user.id, employee_code=spec["employee_code"],
                                     department=spec["department"], designation=spec["designation"])
            self.db.add(profile)
            self.db.flush()
            for class_code, subject_code, role in spec["assignments"]:
                self.db.add(FacultyClass(faculty_id=profile.id, class_section_id=self.classes[class_code].id,
                                         subject_id=self.subjects[subject_code].id if subject_code else None,
                                         role=FacultyRole(role)))
        self.db.flush()

    # --- simulated students -----------------------------------------------------------------------
    def priya(self) -> SimStudent:
        weeks = SEMESTER_WEEKS

        def ramp(start: float, step: float) -> list[float]:
            return [round(start + step * w, 2) for w in range(weeks)]

        os_attendance = [0.82, 0.80, 0.78, 0.75, 0.70, 0.62, 0.55, 0.5, 0.45, 0.45]
        os_hours = [2.0, 2.0, 2.2, 2.2, 2.0, 1.8, 1.8, 1.6, 1.5, 0.6]
        student = SimStudent(
            full_name="Priya Sharma", email="priya.sharma@student.example.com", roll="TA-21", class_code="TE-COMP-A",
            ability=0.55, diligence=0.15, logger=True, take_elective=True, previous_pct=8.1,
            previous_as_sgpa=True, rates_topics=True, target_score=80, weekly_hours_available=16,
        )
        student.plans = {
            "DBMS": SubjectPlan(1.0, [0.93] * weeks, ramp(3.2, 0.12), [0.95] * weeks, [80, 87], [84, 88]),
            "OS": SubjectPlan(-0.6, os_attendance, os_hours, [0.9, 0.9, 0.9, 0.85, 0.8, 0.5, 0.4, 0.3, 0.3, 0.3],
                              [57, 43], [64, 58], skip_assignments={4, 5}),
            "CN": SubjectPlan(0.3, [0.87] * weeks, ramp(2.2, 0.1), [0.9] * weeks, [70, 73], [76, 80], skip_assignments={5}),
            "TOC": SubjectPlan(-0.3, [0.85] * weeks, ramp(2.0, 0.15), [0.95] * weeks, [53, 60]),
            "ML": SubjectPlan(0.1, [0.86] * weeks, ramp(2.6, 0.12), [0.95] * weeks, [63, 67], [72, 76]),
            "HCI": SubjectPlan(0.8, [0.9] * weeks, ramp(1.8, 0.08), [1.0] * weeks, [77, 83]),
        }
        student.prerequisites = {"DBMS": 78.0, "OS": 58.0, "CN": 58.0, "TOC": 62.0, "ML": 66.0, "HCI": None}
        student.topic_confidence = {
            "OS": {"Process Management": 4, "CPU Scheduling": 2, "Process Synchronisation": 2, "Deadlocks": 2,
                   "Memory Management": 3, "File Systems & I/O": 3},
            "TOC": {"Finite Automata": 4, "Regular Expressions & Languages": 3, "Context-Free Grammars": 3,
                    "Pushdown Automata": 2, "Turing Machines": 2},
            "ML": {"Regression": 4, "Classification": 3, "Clustering": 3, "Neural Networks": 2},
            "DBMS": {"SQL & Relational Algebra": 5, "Normalisation": 4, "Transactions & Concurrency": 4},
            "CN": {"Network Layer & Routing": 3, "Transport Layer: TCP/UDP": 4},
        }
        return student

    def random_student(self, index: int, class_code: str, used: set[str]) -> SimStudent:
        rng = self.rng
        while True:
            first, last = rng.choice(self.names["first"]), rng.choice(self.names["last"])
            name = f"{first} {last}"
            if name not in used and name != "Priya Sharma":
                used.add(name)
                break
        ability, diligence = rng.multivariate_normal([0.0, 0.0], [[1.0, 0.35], [0.35, 1.0]])
        trajectory = float(rng.choice([-0.5, -0.25, 0.0, 0.0, 0.25, 0.5]))
        chronic = rng.random() < 0.07
        previous = float(np.clip(62 + 9 * ability + 3.5 * diligence + rng.normal(0, 5), 40, 95))
        prefix = {"TE-COMP-A": "TA", "TE-COMP-B": "TB", "SE-COMP-A": "SA"}[class_code]
        student = SimStudent(
            full_name=name, email=f"{first.lower()}.{last.lower()}.{prefix.lower()}{index:02d}@student.example.com",
            roll=f"{prefix}-{index:02d}", class_code=class_code, ability=float(ability), diligence=float(diligence),
            logger=rng.random() < 0.6, take_elective=rng.random() < 0.7, previous_pct=previous,
            previous_as_sgpa=rng.random() < 0.5, rates_topics=rng.random() < 0.5,
            target_score=int(rng.choice([65, 70, 75, 80, 85])),
            weekly_hours_available=float(rng.choice([10, 12, 14, 16, 18, 20])),
        )
        for code, *_ in next(c for c in self.curriculum["classes"] if c["code"] == class_code)["subjects"]:
            subject_spec = next(s for s in self.curriculum["subjects"] if s["code"] == code)
            difficulty = {"mathematical": 0.5, "theory": 0.2, "programming": 0.1}[subject_spec["category"]]
            aptitude = 0.8 * ability + 0.6 * rng.normal()
            attendance, hours, completion = [], [], []
            for w in range(SEMESTER_WEEKS):
                c_w = diligence + trajectory * (w - 4.5) / 4.5
                attendance.append(_sigmoid(1.85 + 0.8 * c_w - 0.15 * difficulty + rng.normal(0, 0.3) - (1.3 if chronic else 0)))
                boost = 1.25 if w >= SEMESTER_WEEKS - 2 else 1.0
                hours.append(float(np.exp(1.0 + 0.38 * c_w + 0.15 * difficulty + rng.normal(0, 0.25)) * boost))
                completion.append(_sigmoid(1.4 + 1.1 * c_w + rng.normal(0, 0.4)))
            student.plans[code] = SubjectPlan(float(aptitude), attendance, hours, completion)
            prereq_code = self.curriculum["prerequisites"].get(code)
            if prereq_code and rng.random() < 0.85:
                student.prerequisites[code] = float(np.clip(58 + 11 * aptitude + 2 * diligence + rng.normal(0, 9), 15, 98))
            if student.rates_topics:
                student.topic_confidence[code] = {
                    name: int(np.clip(round(3 + 1.1 * aptitude + rng.normal(0, 0.9)), 1, 5))
                    for name, _ in subject_spec["topics"]
                }
        return student

    # --- writing a student's semester ------------------------------------------------------------
    def write_student(self, sim: SimStudent) -> StudentProfile:
        cls = self.classes[sim.class_code]
        user = self._user(sim.email, sim.full_name, RoleName.STUDENT)
        student = StudentProfile(
            user_id=user.id, class_section_id=cls.id, roll_number=sim.roll, program=cls.program,
            year_of_study=cls.year_of_study, semester=cls.semester, target_score=sim.target_score,
            weekly_study_hours_available=sim.weekly_hours_available, session_minutes=60,
            share_with_faculty=True, notify_email=True, onboarding_step=5,
            onboarding_completed_at=datetime.combine(self.semester_start + timedelta(days=13), time(10)),
        )
        self.db.add(student)
        self.db.flush()
        previous = PreviousPerformance(student_id=student.id, semester=cls.semester - 1, backlogs=0)
        if sim.previous_as_sgpa:
            previous.sgpa = round(sim.previous_pct if sim.previous_pct <= 10 else sim.previous_pct / 10 + 0.75, 2)
        else:
            previous.percentage = round(sim.previous_pct, 1)
        self.db.add(previous)

        rng = self.rng
        for code, plan in sim.plans.items():
            cs = self.class_subjects[(sim.class_code, code)]
            if cs.is_elective and not sim.take_elective:
                continue
            subject = self.subjects[code]
            mean_hours = float(np.mean(plan.hours[:4]))
            enrolment = StudentSubject(student_id=student.id, subject_id=subject.id, class_subject_id=cs.id,
                                       self_reported_weekly_hours=round(mean_hours * 2) / 2,
                                       prerequisite_pct=None if sim.prerequisites.get(code) is None
                                       else round(sim.prerequisites[code], 1))
            self.db.add(enrolment)
            self.db.flush()
            self._write_subject_semester(sim, plan, subject, enrolment, rng)
            if sim.rates_topics:
                ratings = sim.topic_confidence.get(code, {})
                for topic in subject.topics:
                    if topic.name in ratings:
                        self.db.add(TopicRating(student_id=student.id, topic_id=topic.id, confidence=ratings[topic.name]))
        self.db.flush()
        return student

    def _write_subject_semester(self, sim: SimStudent, plan: SubjectPlan, subject: Subject,
                                enrolment: StudentSubject, rng: np.random.Generator) -> None:
        attended = held = 0
        given: list[bool] = []  # completion state per assignment
        records: list[Any] = []
        for week in range(SEMESTER_WEEKS):
            snapshot = self.snapshot_day(week)
            if self.week_day(week, 0) > self.today:
                break
            lectures = subject.lectures_per_week - (1 if rng.random() < 0.08 else 0)
            held += lectures
            attended += int(rng.binomial(lectures, min(0.99, plan.attendance[week])))
            if week in ASSIGNMENT_WEEKS:
                given.append(False)
            for i in range(len(given)):
                if not given[i] and i not in plan.skip_assignments and rng.random() < plan.complete_prob[week]:
                    given[i] = True
            records.append(AttendanceRecord(student_subject_id=enrolment.id, lectures_attended=attended,
                                            lectures_held=held, recorded_on=snapshot))
            if given:
                records.append(AssignmentRecord(student_subject_id=enrolment.id, completed_assignments=sum(given),
                                                total_assignments=len(given), recorded_on=snapshot))
            if week in UT_WEEKS and self.week_day(week, 2) <= self.today:
                k = UT_WEEKS.index(week)
                if plan.ut_pct is not None:
                    pct = plan.ut_pct[k]
                else:
                    c_w = sim.diligence
                    prep = (0.75 * plan.aptitude + 0.30 * c_w + 0.30 * (math.log1p(np.mean(plan.hours[:week + 1])) - 1.35)
                            - 0.35 * 0.2)
                    pct = float(np.clip(63 + 13 * prep + rng.normal(0, 7.5), 5, 100))
                marks = round(pct / 100 * 30 * 2) / 2
                records.append(AcademicRecord(student_subject_id=enrolment.id, component=AssessmentComponent.UNIT_TEST,
                                              title=f"Unit Test {k + 1}", marks_obtained=marks, max_marks=30,
                                              assessed_on=self.week_day(week, 2)))
            if subject.has_lab and week in LAB_WEEKS and self.week_day(week, 3) <= self.today:
                k = LAB_WEEKS.index(week)
                pct = plan.lab_pct[k] if plan.lab_pct else float(
                    np.clip(68 + 7 * plan.aptitude + 7 * sim.diligence + rng.normal(0, 7), 20, 100))
                records.append(AcademicRecord(student_subject_id=enrolment.id, component=AssessmentComponent.LAB,
                                              title=f"Lab evaluation {k + 1}", marks_obtained=round(pct / 100 * 25),
                                              max_marks=25, assessed_on=self.week_day(week, 3)))
            if sim.logger:
                minutes_total = int(plan.hours[week] * 60)
                sessions = int(rng.integers(2, 5))
                days = sorted(rng.choice(7, size=sessions, replace=False))
                for d in days:
                    day = self.week_day(week, int(d))
                    minutes = max(15, int(minutes_total / sessions / 5) * 5)
                    if day <= self.today and minutes > 0:
                        records.append(StudyRecord(student_subject_id=enrolment.id, studied_on=day, minutes=minutes,
                                                   source=StudySource.MANUAL))
        self.db.add_all(records)

    # --- replaying predictions ---------------------------------------------------------------------
    def replay_predictions(self, student: StudentProfile, explain_latest: bool, include_last: bool = True) -> None:
        last_week = SEMESTER_WEEKS - 1
        for week in range(FIRST_PREDICTION_WEEK, SEMESTER_WEEKS if include_last else last_week):
            self.predict_week(student, week, explain=explain_latest and week == last_week)

    def predict_week(self, student: StudentProfile, week: int, explain: bool):
        last = week == SEMESTER_WEEKS - 1
        if last:
            as_of, now = self.today, datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=30)
        else:
            as_of = self.snapshot_day(week)
            now = datetime.combine(as_of, time(12, 30))
        return prediction_service.run_prediction(
            self.db, student, PredictionTrigger.SEED, as_of=as_of, now=now, explain=explain,
            with_recommendations=last, with_alerts=True,
        )

    def seed_plans(self, student: StudentProfile) -> None:
        latest = prediction_service.latest_prediction(self.db, student.id)
        if latest is not None:
            plan_service.generate_plan(self.db, student, latest)

    def seed_priya_plans(self, student: StudentProfile) -> None:
        """Two weeks of plan follow-through, skipping Operating Systems (her storyline), then the
        final prediction so the latest prediction reflects the study time those sessions logged."""
        week8 = prediction_service.latest_prediction(self.db, student.id)
        previous = plan_service.generate_plan(self.db, student, week8, start=self.today - timedelta(days=9))
        self._complete(student, previous, upto=self.today - timedelta(days=3), ratio=0.8, skip_codes={"OS"})
        current = plan_service.generate_plan(self.db, student, week8, start=self.today - timedelta(days=2))
        self._complete(student, current, upto=self.today - timedelta(days=1), ratio=0.75, skip_codes={"OS"})
        final = self.predict_week(student, SEMESTER_WEEKS - 1, explain=True)
        current.prediction_id = final.id
        self.db.commit()

    def _complete(self, student: StudentProfile, plan, upto: date, ratio: float, skip_codes: set[str]) -> None:
        enrolments = {e.subject_id: e.id for e in student.subjects}
        for task in plan.tasks:
            if task.subject.code in skip_codes or task.subject_id not in enrolments:
                continue
            if task.scheduled_date <= upto and self.rng.random() < ratio:
                record = StudyRecord(student_subject_id=enrolments[task.subject_id], studied_on=task.scheduled_date,
                                     minutes=task.duration_minutes, source=StudySource.PLAN_TASK,
                                     topic_id=task.topic_id, note=task.title[:200])
                self.db.add(record)
                self.db.flush()
                task.status, task.study_record_id = TaskStatus.COMPLETED, record.id
                task.completed_at = datetime.combine(task.scheduled_date, time(14))
        self.db.commit()

    def seed_reports(self, student: StudentProfile, weeks: int) -> None:
        for back in range(weeks - 1, -1, -1):
            start = week_start(self.today) - timedelta(weeks=back)
            moment = datetime.combine(start + timedelta(days=6), time(18)) if back else None
            try:
                weekly.generate(self.db, student, start=start, now=moment)
            except Exception as exc:  # weeks before the first prediction have nothing to report
                log.debug("No report for week %s: %s", start, exc)
                self.db.rollback()

    def mark_old_alerts_read(self) -> None:
        cutoff = datetime.combine(self.today - timedelta(days=6), time.min)
        self.db.execute(update(Alert).where(Alert.created_at < cutoff).values(is_read=True, read_at=cutoff))
        self.db.commit()

    # --- entry point --------------------------------------------------------------------------------
    def run(self) -> dict[str, Any]:
        logging.getLogger("kairos.notifications").setLevel(logging.WARNING)
        logging.getLogger("kairos.predictions").setLevel(logging.WARNING)
        self.create_reference_data()
        self.create_staff()
        self.db.commit()

        sims: list[SimStudent] = [self.priya()]
        used: set[str] = set()
        for spec in self.curriculum["classes"]:
            start_index = 1
            for i in range(spec["students"] - (1 if spec["code"] == "TE-COMP-A" else 0)):
                index = start_index + i
                if spec["code"] == "TE-COMP-A" and index >= 21:
                    index += 1  # roll TA-21 belongs to Priya
                sims.append(self.random_student(index, spec["code"], used))

        students = []
        for sim in sims:
            student = self.write_student(sim)
            self.db.commit()
            students.append((sim, student))
        for i, (sim, student) in enumerate(students):
            self.replay_predictions(student, explain_latest=False, include_last=(i != 0))
            if (i + 1) % 20 == 0:
                log.info("  replayed %d/%d students", i + 1, len(students))
        for i, (sim, student) in enumerate(students):
            self.db.refresh(student)
            if i == 0:
                self.seed_priya_plans(student)
            else:
                self.seed_plans(student)
            self.seed_reports(student, weeks=6 if i == 0 else 2)
        self.mark_old_alerts_read()
        return {"students": len(students), "classes": len(self.classes), "subjects": len(self.subjects),
                "semester_start": self.semester_start.isoformat()}


def seed(db: Session) -> dict[str, Any]:
    return DemoSeeder(db).run()
