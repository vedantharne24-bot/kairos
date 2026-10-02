from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Annotated, Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, PlainSerializer

T = TypeVar("T")


def _utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# Stored timestamps are naive UTC; serialise them with an explicit "Z" so clients localise correctly.
UTCDateTime = Annotated[datetime, PlainSerializer(_utc, return_type=str)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    message: str


class RecalcOut(BaseModel):
    triggered: bool
    prediction_id: int | None = None
    changes: list[str] = []


class Mutation(BaseModel, Generic[T]):
    item: T
    recalculation: RecalcOut


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


def jsonable(data: Any) -> Any:
    """Serialise nested service output (dates, naive UTC datetimes) consistently."""
    if isinstance(data, dict):
        return {k: jsonable(v) for k, v in data.items()}
    if isinstance(data, (list, tuple)):
        return [jsonable(v) for v in data]
    if isinstance(data, datetime):
        return _utc(data)
    if isinstance(data, date):
        return data.isoformat()
    return data
