"""Demo semester for the college ERP (development only).

Creates the fictional institution and replays ten weeks of college life up to yesterday: lectures with
per-student attendance, unit tests and lab evaluations, semester/course results, and assignments in the
Assignment Portal (online submissions, late work, auto-graded quizzes, teacher grades). Today is left
empty so a teacher can run a live lecture during a demo.

"Priya Sharma" (TE-COMP-A, roll TA-21) follows the persona storyline: improving overall but slipping in
Operating Systems. "Rohan Patil" (TA-36) exists only here — Kairos's demo seed does not create his
account, so he can be used to demonstrate linking a college record by name + PRN.

Everyone is fictional and every run with the same date produces the same data.
"""

from __future__ import annotations

import json
import logging
import math
import random
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy.orm import Session

from campus.config import PACKAGE_ROOT, from_local, get_settings, local_today, week_start
from campus.models import (
    Assessment,
    Assignment,
    AttendanceMark,
    ClassSection,
    Course,
    CourseResult,
    CourseUnit,
    Enrollment,
    LectureSession,
    Mark,
    Offering,
    QuizQuestion,
    SemesterResult,
    Staff,
    Student,
    Submission,
    User,
)
from campus.security import hash_password

log = logging.getLogger("campus.seed")

DATA_DIR = PACKAGE_ROOT / "seed_data"
SEMESTER_WEEKS = 10
UT_WEEKS = (3, 7)
LAB_WEEKS = (4, 8)
ASSIGNMENT_WEEKS = (1, 2, 4, 5, 7, 8)
QUIZ_INDICES = {1, 4}
QUIZ_QUESTIONS = 5
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def grade_for(pct: float) -> str:
    for cutoff, grade in ((90, "O"), (80, "A+"), (70, "A"), (60, "B+"), (50, "B"), (45, "C"), (40, "P")):
        if pct >= cutoff:
            return grade
    return "F"


def make_prn(admission_year: int, division: int, index: int) -> str:
    digits = f"72{admission_year:02d}{division}{index:03d}"
    return digits + LETTERS[sum(int(d) for d in digits) * 7 % len(LETTERS)]


@dataclass
class CoursePlan:
    aptitude: float
    attendance: list[float]
    hours: list[float]  # latent weekly study hours (only shapes marks here)
    completion: list[float]
    ut_pct: list[float] | None = None
    lab_pct: list[float] | None = None
    skip: set[int] = field(default_factory=set)


@dataclass
class SimStudent:
    full_name: str
    email: str
    roll: str
    index: int
    class_code: str
    ability: float
    diligence: float
    take_elective: bool
    previous_pct: float
    plans: dict[str, CoursePlan] = field(default_factory=dict)
    earlier: dict[str, float] = field(default_factory=dict)  # earlier-semester course percentages
    sgpa: list[float] | None = None


class CampusSeeder:
    def __init__(self, db: Session, today: date | None = None):
        settings = get_settings()
        if not settings.seed_demo_password:
            raise RuntimeError("Set CAMPUS_SEED_DEMO_PASSWORD in college/.env before seeding.")
        self.db = db
        self.today = today or local_today()
        self.semester_start = week_start(self.today) - timedelta(weeks=SEMESTER_WEEKS - 1)
        self.rng = random.Random(2026)
        self.password_hash = hash_password(settings.seed_demo_password)
        self.spec = json.loads((DATA_DIR / "institution.json").read_text(encoding="utf-8"))
        self.names = json.loads((DATA_DIR / "names.json").read_text(encoding="utf-8"))
        self.courses: dict[str, Course] = {}
        self.staff: dict[str, Staff] = {}
        self.classes: dict[str, ClassSection] = {}
        self.offerings: dict[tuple[str, str], Offering] = {}

    # --- calendar ----------------------------------------------------------------------------------
    def day(self, week: int, weekday: int) -> date:
        return self.semester_start + timedelta(weeks=week, days=weekday)

    def at(self, day: date, hour: int, minute: int = 0) -> datetime:
        return from_local(datetime.combine(day, time(hour, minute)))

    # --- people & curriculum ---------------------------------------------------------------------------
    def _user(self, email: str, full_name: str, role: str) -> User:
        user = User(email=email, password_hash=self.password_hash, full_name=full_name, role=role,
                    created_at=self.at(self.semester_start - timedelta(days=30), 9))
        self.db.add(user)
        return user

    def create_institution(self) -> None:
        admin = self.spec["admin"]
        self._user(admin["email"], admin["full_name"], "admin")
        for spec in self.spec["courses"]:
            course = Course(code=spec["code"], name=spec["name"], category=spec["category"], credits=spec["credits"],
                            has_lab=spec["has_lab"], internal_max=30, lab_max=spec["lab_max"],
                            lectures_per_week=spec["lectures_per_week"], description=spec["description"],
                            prerequisite_code=spec["prerequisite"])
            course.units = [CourseUnit(unit_no=i + 1, name=name, weightage_pct=weight)
                            for i, (name, weight) in enumerate(spec["units"])]
            self.db.add(course)
            self.courses[course.code] = course
        for spec in self.spec["staff"]:
            user = self._user(spec["email"], spec["full_name"], "faculty")
            staff = Staff(user=user, staff_id=spec["staff_id"], department="Computer Engineering",
                          designation=spec["designation"])
            self.db.add(staff)
            self.staff[staff.staff_id] = staff
        self.db.flush()
        for spec in self.spec["classes"]:
            cls = ClassSection(code=spec["code"], name=spec["name"], program=spec["program"],
                               year_of_study=spec["year_of_study"], semester=spec["semester"],
                               academic_year=self.spec["academic_year"], mentor_id=self.staff[spec["mentor"]].id)
            self.db.add(cls)
            self.db.flush()
            self.classes[cls.code] = cls
            for code, elective, exam_offset, teacher, days in spec["offerings"]:
                course = self.courses[code]
                offering = Offering(class_id=cls.id, course_id=course.id, teacher_id=self.staff[teacher].id,
                                    is_elective=elective, exam_date=self.today + timedelta(days=exam_offset),
                                    planned_lectures=course.lectures_per_week * 13, lecture_days=days)
                self.db.add(offering)
                self.offerings[(cls.code, code)] = offering
        self.db.flush()

    # --- simulated students --------------------------------------------------------------------------
    def priya(self) -> SimStudent:
        def ramp(start: float, step: float) -> list[float]:
            return [round(start + step * w, 2) for w in range(SEMESTER_WEEKS)]

        sim = SimStudent("Priya Sharma", "priya.sharma@student.example.com", "TA-21", 21, "TE-COMP-A",
                         ability=0.55, diligence=0.15, take_elective=True, previous_pct=81.0,
                         sgpa=[7.92, 8.1])
        weeks = SEMESTER_WEEKS
        sim.plans = {
            "DBMS": CoursePlan(1.0, [0.93] * weeks, ramp(3.2, 0.12), [0.95] * weeks, [80, 87], [84, 88]),
            "OS": CoursePlan(-0.6, [0.82, 0.80, 0.78, 0.75, 0.70, 0.62, 0.55, 0.5, 0.45, 0.45],
                             [2.0, 2.0, 2.2, 2.2, 2.0, 1.8, 1.8, 1.6, 1.5, 0.6],
                             [0.9, 0.9, 0.9, 0.85, 0.8, 0.5, 0.4, 0.3, 0.3, 0.3], [57, 43], [64, 58], skip={4, 5}),
            "CN": CoursePlan(0.3, [0.87] * weeks, ramp(2.2, 0.1), [0.9] * weeks, [70, 73], [76, 80], skip={5}),
            "TOC": CoursePlan(-0.3, [0.85] * weeks, ramp(2.0, 0.15), [0.95] * weeks, [53, 60]),
            "ML": CoursePlan(0.1, [0.86] * weeks, ramp(2.6, 0.12), [0.95] * weeks, [63, 67], [72, 76]),
            "HCI": CoursePlan(0.8, [0.9] * weeks, ramp(1.8, 0.08), [1.0] * weeks, [77, 83]),
        }
        sim.earlier = {"DSA": 78.0, "COA": 58.0, "DM": 62.0, "EM3": 66.0, "OOP": 72.0}
        return sim

    def simulated(self, full_name: str, email: str, class_spec: dict[str, Any], index: int, *, ability: float,
                  diligence: float, trajectory: float, chronic: bool, take_elective: bool) -> SimStudent:
        rng = self.rng
        roll = f"{class_spec['roll_prefix']}-{index:02d}"
        previous = _clip(62 + 9 * ability + 3.5 * diligence + rng.gauss(0, 5), 40, 95)
        sim = SimStudent(full_name, email, roll, index, class_spec["code"], ability, diligence, take_elective, previous)
        dependents: dict[str, list[float]] = {}
        for code, *_ in class_spec["offerings"]:
            course = next(c for c in self.spec["courses"] if c["code"] == code)
            difficulty = {"mathematical": 0.5, "theory": 0.2, "programming": 0.1}[course["category"]]
            aptitude = 0.8 * ability + 0.6 * rng.gauss(0, 1)
            attendance, hours, completion = [], [], []
            for w in range(SEMESTER_WEEKS):
                c_w = diligence + trajectory * (w - 4.5) / 4.5
                attendance.append(_sigmoid(1.85 + 0.8 * c_w - 0.15 * difficulty + rng.gauss(0, 0.3)
                                           - (1.3 if chronic else 0)))
                boost = 1.25 if w >= SEMESTER_WEEKS - 2 else 1.0
                hours.append(math.exp(1.0 + 0.38 * c_w + 0.15 * difficulty + rng.gauss(0, 0.25)) * boost)
                completion.append(_sigmoid(1.4 + 1.1 * c_w + rng.gauss(0, 0.4)))
            sim.plans[code] = CoursePlan(aptitude, attendance, hours, completion)
            if course["prerequisite"]:
                dependents.setdefault(course["prerequisite"], []).append(aptitude)
        for code, semester in self.spec["earlier_courses"].get(str(class_spec["semester"]), []):
            linked = dependents.get(code)
            base = sum(linked) / len(linked) if linked else 0.8 * ability + 0.6 * rng.gauss(0, 1)
            sim.earlier[code] = round(_clip(58 + 11 * base + 2 * diligence + rng.gauss(0, 9), 15, 98), 1)
        return sim

    def random_student(self, class_spec: dict[str, Any], index: int, used: set[str]) -> SimStudent:
        rng = self.rng
        while True:
            first, last = rng.choice(self.names["first"]), rng.choice(self.names["last"])
            name = f"{first} {last}"
            if name not in used and name not in ("Priya Sharma", "Rohan Patil"):
                used.add(name)
                break
        z1, z2 = rng.gauss(0, 1), rng.gauss(0, 1)
        ability, diligence = z1, 0.35 * z1 + math.sqrt(1 - 0.35 ** 2) * z2
        prefix = class_spec["roll_prefix"].lower()
        return self.simulated(name, f"{first.lower()}.{last.lower()}.{prefix}{index:02d}@student.example.com",
                              class_spec, index, ability=ability, diligence=diligence,
                              trajectory=rng.choice([-0.5, -0.25, 0.0, 0.0, 0.25, 0.5]), chronic=rng.random() < 0.07,
                              take_elective=rng.random() < 0.7)

    def rohan(self, class_spec: dict[str, Any]) -> SimStudent:
        return self.simulated("Rohan Patil", "rohan.patil@student.example.com", class_spec, 36, ability=-0.45,
                              diligence=-0.7, trajectory=-0.25, chronic=False, take_elective=False)

    # --- writing the semester ---------------------------------------------------------------------------
    def create_offering_calendar(self) -> dict[int, dict[str, Any]]:
        """Lectures, assessments and assignments per offering (shared by every enrolled student)."""
        calendar: dict[int, dict[str, Any]] = {}
        for (class_code, code), offering in self.offerings.items():
            course = self.courses[code]
            days = [int(d) for d in offering.lecture_days.split(",")]
            sessions: list[tuple[int, LectureSession]] = []
            for week in range(SEMESTER_WEEKS):
                for slot, weekday in enumerate(days):
                    held = self.day(week, weekday)
                    if held >= self.today or self.rng.random() < 0.06:  # future, today, or cancelled
                        continue
                    hour = 9 + (offering.id * 2 + slot) % 6
                    unit = course.units[min(len(course.units) - 1, week * len(course.units) // SEMESTER_WEEKS)]
                    session = LectureSession(offering_id=offering.id, held_on=held, topic=unit.name,
                                             started_at=self.at(held, hour), closed_at=self.at(held, hour, 55))
                    sessions.append((week, session))
            self.db.add_all(s for _, s in sessions)
            assessments: list[tuple[int, Assessment]] = []
            for k, week in enumerate(UT_WEEKS):
                if self.day(week, 2) < self.today:
                    assessments.append((week, Assessment(offering_id=offering.id, kind="unit_test",
                                                         title=f"Unit Test {k + 1}", max_marks=30,
                                                         held_on=self.day(week, 2))))
            if course.has_lab:
                for k, week in enumerate(LAB_WEEKS):
                    if self.day(week, 3) < self.today:
                        assessments.append((week, Assessment(offering_id=offering.id, kind="lab",
                                                             title=f"Lab evaluation {k + 1}", max_marks=25,
                                                             held_on=self.day(week, 3))))
            self.db.add_all(a for _, a in assessments)
            assignments: list[tuple[int, int, Assignment]] = []
            for k, week in enumerate(ASSIGNMENT_WEEKS):
                released = self.day(week, 0)
                if released > self.today:
                    continue
                unit_no = min(k + 1, len(course.units))
                unit = course.units[unit_no - 1]
                quiz = k in QUIZ_INDICES
                assignment = Assignment(
                    offering_id=offering.id, kind="quiz" if quiz else "submission",
                    title=f"{'Quiz' if quiz else 'Assignment'} {k + 1}: {unit.name}",
                    instructions=(f"Online quiz on {unit.name}. One attempt; scored automatically."
                                  if quiz else f"Solve the problem set on {unit.name} and upload your answers "
                                               "as a single PDF (or type them below)."),
                    unit_no=unit_no, max_marks=10, released_at=self.at(released, 9),
                    due_at=self.at(released + timedelta(days=7), 23, 59))
                if quiz:
                    for q in range(QUIZ_QUESTIONS):
                        assignment.questions.append(QuizQuestion(
                            position=q, prompt=f"{unit.name} — concept check {q + 1}: choose the correct statement.",
                            options=[f"Statement {n}" for n in "ABCD"], correct_index=(k + q) % 4))
                assignments.append((k, week, assignment))
            self.db.add_all(a for _, _, a in assignments)
            calendar[offering.id] = {"sessions": sessions, "assessments": assessments, "assignments": assignments}
        self.db.flush()
        return calendar

    def write_student(self, sim: SimStudent, calendar: dict[int, dict[str, Any]], class_spec: dict[str, Any]) -> None:
        rng = self.rng
        user = self._user(sim.email, sim.full_name, "student")
        student = Student(user=user, prn=make_prn(class_spec["admission_year"], class_spec["division"], sim.index),
                          roll_no=sim.roll, class_id=self.classes[sim.class_code].id)
        self.db.add(student)
        self.db.flush()
        semester = class_spec["semester"]
        sgpa = sim.sgpa or [round(_clip(sim.previous_pct / 10 + 0.75 + rng.gauss(0, 0.3), 4, 10), 2),
                            round(_clip(sim.previous_pct / 10 + 0.75, 4, 10), 2)]
        for offset, value in zip((2, 1), sgpa):
            if semester - offset >= 1:
                backlogs = 1 if value < 5.5 and rng.random() < 0.5 else 0
                self.db.add(SemesterResult(student_id=student.id, semester=semester - offset, sgpa=value,
                                           backlogs=backlogs,
                                           declared_on=self.semester_start - timedelta(days=30 + 180 * (offset - 1))))
        for code, pct in sim.earlier.items():
            past_semester = dict(self.spec["earlier_courses"][str(semester)])[code]
            self.db.add(CourseResult(student_id=student.id, course_code=code, semester=past_semester,
                                     percentage=pct, grade=grade_for(pct)))
        rows: list[Any] = []
        for code, plan in sim.plans.items():
            offering = self.offerings[(sim.class_code, code)]
            if offering.is_elective and not sim.take_elective:
                continue
            rows.append(Enrollment(student_id=student.id, offering_id=offering.id))
            cal = calendar[offering.id]
            for week, session in cal["sessions"]:
                present = rng.random() < min(0.99, plan.attendance[week])
                rows.append(AttendanceMark(session_id=session.id, student_id=student.id, present=present,
                                           method=("code" if rng.random() < 0.85 else "manual") if present else "auto",
                                           marked_at=session.closed_at))
            ut_index = lab_index = 0
            for week, assessment in cal["assessments"]:
                if assessment.kind == "unit_test":
                    if plan.ut_pct is not None:
                        pct = plan.ut_pct[ut_index]
                    else:
                        study = math.log1p(sum(plan.hours[:week + 1]) / (week + 1)) - 1.35
                        prep = 0.75 * plan.aptitude + 0.30 * sim.diligence + 0.30 * study - 0.07
                        pct = _clip(63 + 13 * prep + rng.gauss(0, 7.5), 5, 100)
                    ut_index += 1
                    marks: float | None = round(pct / 100 * 30 * 2) / 2
                else:
                    pct = plan.lab_pct[lab_index] if plan.lab_pct else _clip(
                        68 + 7 * plan.aptitude + 7 * sim.diligence + rng.gauss(0, 7), 20, 100)
                    lab_index += 1
                    marks = float(round(pct / 100 * 25))
                if plan.ut_pct is None and rng.random() < 0.02:
                    marks = None  # absent
                rows.append(Mark(assessment_id=assessment.id, student_id=student.id, marks=marks))
            rows.extend(self._coursework(sim, plan, student, cal["assignments"]))
        self.db.add_all(rows)

    def _coursework(self, sim: SimStudent, plan: CoursePlan, student: Student,
                    assignments: list[tuple[int, int, Assignment]]) -> list[Submission]:
        rng = self.rng
        now = from_local(datetime.combine(self.today, time(8)))
        submissions = []
        for k, release_week, assignment in assignments:
            if k in plan.skip:
                continue
            submitted: datetime | None = None
            for week in range(release_week, SEMESTER_WEEKS):
                if rng.random() < plan.completion[week]:
                    first_day = 0 if week > release_week else 1
                    when = self.at(self.day(week, rng.randint(first_day, 6)), rng.randint(10, 22), rng.randint(0, 59))
                    if when < now:
                        submitted = when
                    break
            if submitted is None or (assignment.kind == "quiz" and submitted > assignment.due_at):
                continue
            quality = _clip(65 + 12 * plan.aptitude + 6 * sim.diligence + rng.gauss(0, 10), 10, 100)
            if submitted > assignment.due_at:
                quality = max(0, quality - 10)
            if assignment.kind == "quiz":
                correct = round(quality / 100 * QUIZ_QUESTIONS)
                answers = [q.correct_index if i < correct else (q.correct_index + 1) % 4
                           for i, q in enumerate(assignment.questions)]
                rng.shuffle(answers)
                right = sum(1 for q, a in zip(assignment.questions, answers) if a == q.correct_index)
                submissions.append(Submission(assignment_id=assignment.id, student_id=student.id, submitted_at=submitted,
                                              answers=answers, score=round(right / QUIZ_QUESTIONS * assignment.max_marks, 2),
                                              graded_at=submitted, auto_graded=True,
                                              feedback=f"Auto-graded: {right} of {QUIZ_QUESTIONS} correct."))
            else:
                graded_at = max(submitted, assignment.due_at) + timedelta(days=3)
                graded = graded_at < now
                submissions.append(Submission(
                    assignment_id=assignment.id, student_id=student.id, submitted_at=submitted,
                    text_answer="Answers attached.", file_name=f"{student.prn}_A{k + 1}.pdf",
                    score=round(quality / 10 * 2) / 2 if graded else None,
                    graded_at=graded_at if graded else None,
                    feedback=("Well structured." if quality >= 75 else "Show the intermediate steps.") if graded else ""))
        return submissions

    # --- entry point --------------------------------------------------------------------------------
    def run(self) -> dict[str, Any]:
        self.create_institution()
        calendar = self.create_offering_calendar()
        used: set[str] = set()
        count = 0
        for class_spec in self.spec["classes"]:
            sims: list[SimStudent] = []
            for index in range(1, class_spec["students"] + 1):
                if class_spec["code"] == "TE-COMP-A" and index == 21:
                    sims.append(self.priya())
                elif class_spec["code"] == "TE-COMP-A" and index == 36:
                    sims.append(self.rohan(class_spec))
                else:
                    sims.append(self.random_student(class_spec, index, used))
            for sim in sims:
                self.write_student(sim, calendar, class_spec)
                count += 1
            self.db.flush()
        self.db.commit()
        return {"students": count, "classes": len(self.classes), "courses": len(self.courses),
                "staff": len(self.staff), "semester_start": self.semester_start.isoformat()}


def seed(db: Session) -> dict[str, Any]:
    return CampusSeeder(db).run()
