"""Personalised 7-day study plan generation and task tracking.

Allocation: the student's weekly study budget is split across subjects in proportion to
priority^1.3 (with a small floor so no subject is abandoned), converted into sessions of the
student's preferred length, filled with topics ordered by self-rated weakness and exam weightage,
and spread over the student's study days so a subject is not scheduled after its exam.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import DomainValidationError, NotFoundError
from app.core.time import local_today, utcnow
from app.models import (
    Prediction,
    StudentProfile,
    StudentSubject,
    StudyPlan,
    StudyPlanTask,
    StudyRecord,
    Subject,
    Topic,
    TopicRating,
)
from app.models.enums import PlanStatus, RiskLevel, StudySource, TaskStatus, TaskType
from app.services import achievement_service

DAY_CODES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
PLAN_DAYS = 7
MIN_SHARE = 0.06
PRIORITY_EXPONENT = 1.3
MOCK_TEST_MINUTES = 120


@dataclass
class Session_:
    subject: Subject
    task_type: TaskType
    title: str
    minutes: int
    topic_id: int | None
    rationale: str
    exam_date: date | None
    priority: float


def _topic_queue(topics: list[Topic], ratings: dict[int, int]) -> list[tuple[Topic, int | None]]:
    def key(topic: Topic):
        confidence = ratings.get(topic.id)
        return (confidence if confidence is not None else 3, -topic.weightage_pct, topic.position)

    ordered = sorted(topics, key=key)
    queue = [(t, ratings.get(t.id)) for t in ordered if ratings.get(t.id) != 5]
    return queue or [(t, ratings.get(t.id)) for t in ordered]


def _build_sessions(db: Session, student: StudentProfile, prediction: Prediction, budget: int) -> list[Session_]:
    session_minutes = student.session_minutes
    eligible = [sp for sp in prediction.subjects
                if sp.features.get("_days_to_exam") is None or sp.features.get("_days_to_exam") > 0]
    if not eligible:
        return []
    weights = {sp.subject_id: max(sp.priority_score, 5.0) ** PRIORITY_EXPONENT for sp in eligible}
    total = sum(weights.values())
    shares = {k: max(MIN_SHARE, v / total) for k, v in weights.items()}
    norm = sum(shares.values())
    allocation = {k: budget * v / norm for k, v in shares.items()}

    subject_ids = [sp.subject_id for sp in eligible]
    topics: dict[int, list[Topic]] = defaultdict(list)
    for topic in db.scalars(select(Topic).where(Topic.subject_id.in_(subject_ids)).order_by(Topic.position)):
        topics[topic.subject_id].append(topic)
    ratings = dict(db.execute(select(TopicRating.topic_id, TopicRating.confidence)
                              .where(TopicRating.student_id == student.id)).all())

    sessions: list[Session_] = []
    for sp in sorted(eligible, key=lambda s: s.priority_score, reverse=True):
        subject, f = sp.subject, sp.features
        days_to_exam = f.get("_days_to_exam")
        exam_date = local_today() + timedelta(days=days_to_exam) if days_to_exam is not None else None
        count = max(1, round(allocation[sp.subject_id] / session_minutes))
        planned: list[Session_] = []
        if (f.get("_pending_assignments") or 0) > 0:
            planned.append(Session_(subject, TaskType.ASSIGNMENT, f"Finish pending {subject.name} assignment",
                                    session_minutes, None, f"{f['_pending_assignments']} assignment(s) pending.",
                                    exam_date, sp.priority_score))
        near_exam = days_to_exam is not None and days_to_exam <= 21 and sp.risk_level != RiskLevel.LOW
        if near_exam and count >= 2:
            planned.append(Session_(subject, TaskType.PRACTICE, f"Previous-year questions — {subject.name}",
                                    session_minutes, None, f"Exam in {days_to_exam} days: practise under time limits.",
                                    exam_date, sp.priority_score))
        if days_to_exam is not None and days_to_exam <= 10 and sp.risk_level == RiskLevel.HIGH and count >= 3:
            planned.append(Session_(subject, TaskType.MOCK_TEST, f"Timed mock test — {subject.name}",
                                    max(session_minutes, MOCK_TEST_MINUTES), None,
                                    "High-risk subject close to the exam: check readiness end-to-end.",
                                    exam_date, sp.priority_score))
        queue = _topic_queue(topics[sp.subject_id], ratings)
        i = 0
        while len(planned) < count:
            if queue:
                topic, confidence = queue[i % len(queue)]
                learn = confidence is None or confidence <= 2
                if confidence is None:
                    reason = f"Unit {topic.unit_no} · {topic.weightage_pct:g}% of the exam."
                else:
                    reason = f"You rated this topic {confidence}/5 · {topic.weightage_pct:g}% of the exam."
                planned.append(Session_(subject, TaskType.LEARN if learn else TaskType.REVISE,
                                        f"{'Strengthen' if learn else 'Revise'}: {topic.name}", session_minutes,
                                        topic.id, reason, exam_date, sp.priority_score))
            else:
                planned.append(Session_(subject, TaskType.REVISE, f"Revise {subject.name} notes", session_minutes,
                                        None, "General revision.", exam_date, sp.priority_score))
            i += 1
        sessions.extend(planned[:max(count, 1)])
    return sessions


def generate_plan(db: Session, student: StudentProfile, prediction: Prediction, start: date | None = None) -> StudyPlan:
    start = start or local_today()
    end = start + timedelta(days=PLAN_DAYS - 1)
    budget = int(round(student.weekly_study_hours_available * 60))
    days = [start + timedelta(days=i) for i in range(PLAN_DAYS)
            if DAY_CODES[(start + timedelta(days=i)).weekday()] in student.study_day_list]
    if not days:
        days = [start + timedelta(days=i) for i in range(PLAN_DAYS)]

    sessions = _build_sessions(db, student, prediction, budget)
    daily_cap = math.ceil(budget / len(days)) + student.session_minutes // 2

    # Interleave subjects (round-robin by priority) so each subject's sessions spread across the week.
    by_subject: dict[int, list[Session_]] = defaultdict(list)
    for s in sessions:
        by_subject[s.subject.id].append(s)
    order = sorted(by_subject, key=lambda sid: by_subject[sid][0].priority, reverse=True)
    interleaved: list[Session_] = []
    while any(by_subject.values()):
        for sid in order:
            if by_subject[sid]:
                interleaved.append(by_subject[sid].pop(0))

    load: dict[date, int] = defaultdict(int)
    per_day_subjects: dict[date, set[int]] = defaultdict(set)
    tasks: list[StudyPlanTask] = []
    for s in interleaved:
        allowed = [d for d in days if s.exam_date is None or d < s.exam_date] or days[:1]
        fitting = [d for d in allowed if load[d] + s.minutes <= daily_cap] or allowed
        day = min(fitting, key=lambda d: (s.subject.id in per_day_subjects[d], load[d], d))
        load[day] += s.minutes
        per_day_subjects[day].add(s.subject.id)
        tasks.append(StudyPlanTask(subject_id=s.subject.id, subject=s.subject, topic_id=s.topic_id, title=s.title,
                                   task_type=s.task_type, scheduled_date=day, duration_minutes=min(s.minutes, 480),
                                   rationale=s.rationale))
    for day in days:
        for position, task in enumerate(t for t in tasks if t.scheduled_date == day):
            task.position = position

    for plan in db.scalars(select(StudyPlan).where(StudyPlan.student_id == student.id,
                                                   StudyPlan.status == PlanStatus.ACTIVE)):
        plan.status = PlanStatus.ARCHIVED
    plan = StudyPlan(student_id=student.id, prediction_id=prediction.id, week_start=start, week_end=end,
                     total_planned_minutes=sum(t.duration_minutes for t in tasks), status=PlanStatus.ACTIVE,
                     config={"budget_minutes": budget, "session_minutes": student.session_minutes,
                             "study_days": student.study_day_list}, tasks=tasks)
    db.add(plan)
    db.commit()
    return plan


def current_plan(db: Session, student_id: int) -> StudyPlan | None:
    return db.scalars(
        select(StudyPlan).where(StudyPlan.student_id == student_id, StudyPlan.status == PlanStatus.ACTIVE)
        .options(selectinload(StudyPlan.tasks)).order_by(StudyPlan.generated_at.desc()).limit(1)
    ).first()


def get_task(db: Session, student_id: int, task_id: int) -> StudyPlanTask:
    task = db.scalars(select(StudyPlanTask).join(StudyPlan)
                      .where(StudyPlanTask.id == task_id, StudyPlan.student_id == student_id)).first()
    if task is None:
        raise NotFoundError("Task not found.")
    return task


def _enrolment(db: Session, student_id: int, subject_id: int) -> StudentSubject:
    enrolment = db.scalar(select(StudentSubject).where(StudentSubject.student_id == student_id,
                                                       StudentSubject.subject_id == subject_id,
                                                       StudentSubject.is_active.is_(True)))
    if enrolment is None:
        raise DomainValidationError("You are not enrolled in that subject.")
    return enrolment


def update_task(db: Session, student: StudentProfile, task: StudyPlanTask, changes: dict[str, Any]) -> StudyPlanTask:
    plan = task.plan
    if plan.status != PlanStatus.ACTIVE:
        raise DomainValidationError("Only tasks in your current plan can be changed.")
    if "scheduled_date" in changes and changes["scheduled_date"] is not None:
        new_date = changes["scheduled_date"]
        if not plan.week_start <= new_date <= plan.week_end:
            raise DomainValidationError(f"Pick a date between {plan.week_start:%d %b} and {plan.week_end:%d %b}.")
        task.scheduled_date = new_date
    if changes.get("duration_minutes") is not None:
        if task.status == TaskStatus.COMPLETED:
            raise DomainValidationError("Un-complete the task before changing its duration.")
        task.duration_minutes = changes["duration_minutes"]
    if changes.get("title"):
        task.title = changes["title"]

    status = changes.get("status")
    if status is not None and status != task.status:
        today = local_today()
        if status == TaskStatus.COMPLETED:
            enrolment = _enrolment(db, student.id, task.subject_id)
            record = StudyRecord(student_subject_id=enrolment.id, studied_on=today, minutes=task.duration_minutes, source=StudySource.PLAN_TASK, topic_id=task.topic_id,
                                 note=task.title[:200])
            db.add(record)
            db.flush()
            task.study_record_id, task.completed_at = record.id, utcnow()
        elif task.status == TaskStatus.COMPLETED:
            if task.study_record_id:
                record = db.get(StudyRecord, task.study_record_id)
                if record is not None:
                    db.delete(record)
            task.study_record_id, task.completed_at = None, None
        task.status = status
    if changes.get("confidence") is not None and task.topic_id:
        rating = db.scalar(select(TopicRating).where(TopicRating.student_id == student.id,
                                                     TopicRating.topic_id == task.topic_id))
        if rating is None:
            db.add(TopicRating(student_id=student.id, topic_id=task.topic_id, confidence=changes["confidence"]))
        else:
            rating.confidence = changes["confidence"]
    plan.total_planned_minutes = sum(t.duration_minutes for t in plan.tasks)
    db.flush()
    achievement_service.after_task_update(db, student, plan, local_today())
    db.commit()
    return task


def add_custom_task(db: Session, student: StudentProfile, plan: StudyPlan, subject_id: int, title: str,
                    scheduled_date: date, duration_minutes: int) -> StudyPlanTask:
    _enrolment(db, student.id, subject_id)
    if not plan.week_start <= scheduled_date <= plan.week_end:
        raise DomainValidationError(f"Pick a date between {plan.week_start:%d %b} and {plan.week_end:%d %b}.")
    task = StudyPlanTask(plan_id=plan.id, subject_id=subject_id, title=title, task_type=TaskType.CUSTOM,
                         scheduled_date=scheduled_date, duration_minutes=duration_minutes, is_custom=True,
                         position=sum(1 for t in plan.tasks if t.scheduled_date == scheduled_date),
                         rationale="Added by you.")
    db.add(task)
    db.flush()
    db.refresh(plan)
    plan.total_planned_minutes = sum(t.duration_minutes for t in plan.tasks)
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, task: StudyPlanTask) -> None:
    if task.status == TaskStatus.COMPLETED:
        raise DomainValidationError("Completed tasks are kept as part of your study history.")
    plan = task.plan
    db.delete(task)
    db.flush()
    plan.total_planned_minutes = sum(t.duration_minutes for t in plan.tasks if t.id != task.id)
    db.commit()


def plan_progress(plan: StudyPlan) -> dict[str, Any]:
    tasks = plan.tasks
    planned = sum(t.duration_minutes for t in tasks)
    done = sum(t.duration_minutes for t in tasks if t.status == TaskStatus.COMPLETED)
    by_subject: dict[str, dict[str, int]] = defaultdict(lambda: {"planned": 0, "completed": 0})
    for t in tasks:
        by_subject[t.subject.name]["planned"] += t.duration_minutes
        if t.status == TaskStatus.COMPLETED:
            by_subject[t.subject.name]["completed"] += t.duration_minutes
    return {
        "tasks_total": len(tasks),
        "tasks_completed": sum(t.status == TaskStatus.COMPLETED for t in tasks),
        "minutes_planned": planned,
        "minutes_completed": done,
        "completion_pct": round(done / planned * 100, 1) if planned else 0.0,
        "by_subject": [{"subject": k, **v} for k, v in by_subject.items()],
    }
