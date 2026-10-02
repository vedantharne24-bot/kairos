from __future__ import annotations

from fastapi import APIRouter, status

from app.auth.dependencies import DbSession, OnboardedStudent
from app.core.errors import DomainValidationError, NotFoundError
from app.models import StudyPlan
from app.schemas.common import Message
from app.schemas.planning import PlanOut, TaskCreate, TaskMutationOut, TaskOut, TaskUpdate
from app.services import plan_service, prediction_service

router = APIRouter(prefix="/study-plans", tags=["study-plans"])


def plan_out(db, student, plan: StudyPlan) -> PlanOut:
    latest = prediction_service.latest_prediction(db, student.id)
    return PlanOut(
        id=plan.id, week_start=plan.week_start, week_end=plan.week_end,
        total_planned_minutes=plan.total_planned_minutes, generated_at=plan.generated_at,
        prediction_id=plan.prediction_id, is_stale=latest is not None and plan.prediction_id != latest.id,
        config=plan.config or {}, tasks=[TaskOut.model_validate(t) for t in plan.tasks],
        progress=plan_service.plan_progress(plan),
    )


@router.get("/current", response_model=PlanOut)
def current(student: OnboardedStudent, db: DbSession):
    plan = plan_service.current_plan(db, student.id)
    if plan is None:
        raise NotFoundError("No study plan yet. Generate one from your latest prediction.")
    return plan_out(db, student, plan)


@router.post("/generate", response_model=PlanOut, status_code=status.HTTP_201_CREATED)
def generate(student: OnboardedStudent, db: DbSession):
    """Build a fresh 7-day plan from the latest prediction (the previous plan is archived)."""
    prediction = prediction_service.latest_prediction(db, student.id)
    if prediction is None:
        raise DomainValidationError("Generate a prediction first.")
    plan = plan_service.generate_plan(db, student, prediction)
    return plan_out(db, student, plan_service.current_plan(db, student.id) or plan)


@router.patch("/tasks/{task_id}", response_model=TaskMutationOut)
def update_task(task_id: int, data: TaskUpdate, student: OnboardedStudent, db: DbSession):
    """Complete / un-complete / skip, reschedule, resize or rename a task. Completing logs study time."""
    task = plan_service.get_task(db, student.id, task_id)
    plan_service.update_task(db, student, task, data.model_dump(exclude_unset=True))
    recalc = prediction_service.maybe_recalculate(db, student) if data.status is not None else None
    db.refresh(task)
    return TaskMutationOut(task=TaskOut.model_validate(task), progress=plan_service.plan_progress(task.plan),
                           recalculation=recalc.__dict__ if recalc else None)


@router.post("/current/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def add_task(data: TaskCreate, student: OnboardedStudent, db: DbSession):
    plan = plan_service.current_plan(db, student.id)
    if plan is None:
        raise NotFoundError("No active study plan.")
    task = plan_service.add_custom_task(db, student, plan, data.subject_id, data.title, data.scheduled_date,
                                        data.duration_minutes)
    return TaskOut.model_validate(task)


@router.delete("/tasks/{task_id}", response_model=Message)
def delete_task(task_id: int, student: OnboardedStudent, db: DbSession):
    plan_service.delete_task(db, plan_service.get_task(db, student.id, task_id))
    return Message(message="Task removed.")
