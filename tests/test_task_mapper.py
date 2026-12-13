import json
from uuid import UUID

import pytest

from distributed_task_executor.adapters.task_mapper import (
    InvalidTaskRecord,
    task_from_record,
    task_to_record,
)
from distributed_task_executor.core.models import Task, TaskPayload, TaskStatus
from distributed_task_executor.core.task_state import (
    DeadLetterState,
    FailedState,
    PendingState,
    RunningState,
    SucceededState,
)

TASK_ID = UUID("7f1c2f0e-58a4-4c39-9a52-0d7d4b1f6a11")


def task_with(state) -> Task:
    return Task.rehydrate(
        state=state,
        task_id=TASK_ID,
        payload=TaskPayload(delay_seconds=5),
        retry_count=2,
        retry_limit=7)


@pytest.mark.parametrize(
    "state",
    [PendingState(), RunningState(), SucceededState(), FailedState(), DeadLetterState()],
    ids=lambda state: state.status)
def test_every_state_survives_storage(state):
    restored = task_from_record(task_to_record(task_with(state)))

    assert type(restored.state) is type(state)


def test_every_field_survives_storage():
    restored = task_from_record(task_to_record(task_with(FailedState())))

    assert restored.task_id == TASK_ID
    assert restored.payload == TaskPayload(delay_seconds=5)
    assert restored.retry_count == 2
    assert restored.retry_limit == 7


# Written by hand, so a change to the stored format fails here instead of going
# unnoticed, as it would if both directions changed together.
STORED = {
    "task_id": str(TASK_ID),
    "status": "Failed",
    "payload": {"delay_seconds": 5},
    "retry_count": 2,
    "retry_limit": 7,
}


def test_stored_format():
    assert json.loads(task_to_record(task_with(FailedState()))) == STORED


@pytest.mark.parametrize(
    "stored, problem",
    [
        (STORED | {"status": "Paused"}, "Paused"),
        (STORED | {"retry_limit": 11}, "retry_limit"),
        (STORED | {"retry_limit": -1}, "retry_limit"),
        (STORED | {"retry_count": 8}, "Retry count"),
        (STORED | {"retry_count": "2"}, "retry_count"),
        ({key: value for key, value in STORED.items() if key != "retry_limit"}, "retry_limit"),
    ],
    ids=[
        "unknown state",
        "Retry limit too high",
        "Retry limit too low",
        "Retry count above Retry limit",
        "Retry count stored as text",
        "missing Retry limit",
    ])
def test_a_record_that_breaks_the_rules_raises_and_names_the_problem(stored, problem):
    with pytest.raises(InvalidTaskRecord, match=problem):
        task_from_record(json.dumps(stored))


def test_a_record_that_is_not_json_raises():
    with pytest.raises(InvalidTaskRecord):
        task_from_record("not json")
