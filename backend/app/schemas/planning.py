from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.models.enums import TaskStatus, TaskType
from app.schemas.common import ORMModel, UTCDateTime


class TaskOut(ORMModel):
    id: int
    subject_id: int
    subject_name: str
    subject_code: str
    topic_id: int | None
    topic_name: str | None
    title: str
    task_type: TaskType
    scheduled_date: date
    duration_minutes: int
    status: TaskStatus
    completed_at: UTCDateTime | None
    position: int
    is_custom: bool
    rationale: str

    @model_validator(mode="before")
    @classmethod
    def _flatten(cls, data: Any):
        if not isinstance(data, dict):
            return {
                "id": data.id, "subject_id": data.subject_id, "subject_name": data.subject.name,
                "subject_code": data.subject.code, "topic_id": data.topic_id,
                "topic_name": data.topic.name if data.topic else None, "title": data.title,
                "task_type": data.task_type, "scheduled_date": data.scheduled_date,
                "duration_minutes": data.duration_minutes, "status": data.status, "completed_at": data.completed_at,
                "position": data.position, "is_custom": data.is_custom, "rationale": data.rationale,
            }
        return data


class ProgressOut(BaseModel):
    tasks_total: int
    tasks_completed: int
    minutes_planned: int
    minutes_completed: int
    completion_pct: float
    by_subject: list[dict[str, Any]]


class PlanOut(BaseModel):
    id: int
    week_start: date
    week_end: date
    total_planned_minutes: int
    generated_at: UTCDateTime
    prediction_id: int | None
    is_stale: bool
    config: dict[str, Any]
    tasks: list[TaskOut]
    progress: ProgressOut


class TaskUpdate(BaseModel):
    status: TaskStatus | None = None
    scheduled_date: date | None = None
    duration_minutes: int | None = Field(default=None, ge=10, le=480)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    confidence: int | None = Field(default=None, ge=1, le=5)


class TaskCreate(BaseModel):
    subject_id: int
    title: str = Field(min_length=1, max_length=200)
    scheduled_date: date
    duration_minutes: int = Field(ge=10, le=480)


class TaskMutationOut(BaseModel):
    task: TaskOut
    progress: ProgressOut
    recalculation: dict[str, Any] | None = None
