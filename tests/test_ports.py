import importlib
from dataclasses import FrozenInstanceError, fields
from uuid import uuid4

import pytest

from distributed_task_executor.application.ports import (
    Lease,
    LeaseLost,
    TaskAlreadyExists,
    TaskChanged,
    TaskNotFound,
    WriteRefused,
)


def test_ports_module_imports() -> None:
    importlib.import_module("distributed_task_executor.application.ports")


def test_lease_holds_task_worker_and_attempt_but_no_expiry() -> None:
    task_id = uuid4()

    lease = Lease(task_id=task_id, worker_id="worker-1", attempt=2)

    assert (lease.task_id, lease.worker_id, lease.attempt) == (task_id, "worker-1", 2)
    assert [field.name for field in fields(Lease)] == [
        "task_id",
        "worker_id",
        "attempt",
    ]


def test_lease_cannot_change_after_creation() -> None:
    lease = Lease(task_id=uuid4(), worker_id="worker-1", attempt=1)

    with pytest.raises(FrozenInstanceError):
        lease.attempt = 2  # type: ignore[misc]


@pytest.mark.parametrize("refusal", [LeaseLost, TaskChanged])
def test_refused_writes_can_be_caught_as_one_kind(refusal: type[WriteRefused]) -> None:
    with pytest.raises(WriteRefused):
        raise refusal("refused")


@pytest.mark.parametrize("missing_or_duplicate", [TaskNotFound, TaskAlreadyExists])
def test_missing_or_duplicate_tasks_are_not_refused_writes(
    missing_or_duplicate: type[Exception],
) -> None:
    assert not issubclass(missing_or_duplicate, WriteRefused)
