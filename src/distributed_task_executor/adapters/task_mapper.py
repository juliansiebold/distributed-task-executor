"""Turns a Task into a JSON record for storage, and a stored record back into a Task.

The Task itself knows nothing about storage formats (ADR 002), so every State
Store adapter uses these two functions.
"""

from pydantic import BaseModel, ConfigDict, ValidationError

from distributed_task_executor.core.models import Task, TaskId, TaskPayload, TaskStatus
from distributed_task_executor.core.task_state import (
    DeadLetterState,
    FailedState,
    PendingState,
    RunningState,
    SucceededState,
)

STATES = {
    state.status: state
    for state in (PendingState, RunningState, FailedState, SucceededState, DeadLetterState)
}


class InvalidTaskRecord(Exception):
    """A stored record isn't valid JSON, or breaks the rules for a Task."""


class TaskRecord(BaseModel):
    """The stored form of a Task. Its state is stored as a status, not an object."""

    # Refuses a number stored as text instead of converting it.
    model_config = ConfigDict(strict=True)

    task_id: TaskId
    status: TaskStatus
    payload: TaskPayload
    retry_count: int
    retry_limit: int


def task_to_record(task: Task) -> str:
    return TaskRecord(
        task_id=task.task_id,
        status=task.state.status,
        payload=task.payload,
        retry_count=task.retry_count,
        retry_limit=task.retry_limit).model_dump_json()


def task_from_record(record: str) -> Task:
    """Restores a stored Task, or raises `InvalidTaskRecord` if the record is invalid."""
    try:
        stored = TaskRecord.model_validate_json(record)
        return Task.rehydrate(
            state=STATES[stored.status](),
            task_id=stored.task_id,
            payload=stored.payload,
            retry_count=stored.retry_count,
            retry_limit=stored.retry_limit)
    except ValidationError as error:
        raise InvalidTaskRecord(f"The stored Task can't be restored: {error}") from error
