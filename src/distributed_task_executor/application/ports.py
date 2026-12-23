"""Ports the application owns for the State Store and the Task Queue.

Contracts use the domain terms from `GLOSSARY.md`, never Redis or SQL concepts.
Adapters implement these Protocols, and the shared contract suite (#3) checks
that they keep the rules documented here.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

from distributed_task_executor.core.models import Task, TaskId

WorkerId = str


class WriteRefused(Exception):
    """A write to the State Store was refused, and nothing was changed."""


class LeaseLost(WriteRefused):
    """The Lease has expired, belongs to another Worker or is for a stale Attempt."""


class TaskChanged(WriteRefused):
    """The Task is no longer in the state the State Store loaded it in."""


class TaskLeased(WriteRefused):
    """A Worker holds a valid Lease on the Task, so only that Worker can change it."""


class TaskNotFound(Exception):
    """No Task with this Task ID is stored."""


class TaskAlreadyExists(Exception):
    """A Task with this Task ID is already stored."""


class TaskUnreadable(Exception):
    """A Task is stored under this Task ID, but its record can't be read.

    Only our own code writes records, so this means a bug, or processes running
    different versions of the code. It isn't a race, unlike `TaskException`
    from `claim`, so a caller mustn't drop it silently.
    """


@dataclass(frozen=True)
class Lease:
    """A Worker's exclusive, time-limited claim on one Task.

    It has no expiry time: only the State Store's clock decides when a Lease
    expires (ADR 005). The Attempt number is the Lease token.
    """

    task_id: TaskId
    worker_id: WorkerId
    attempt: int


class TaskQueue(Protocol):
    """The ordered line of Task IDs waiting to be claimed by a Worker.

    It holds Task IDs, never Task state. The same Task ID may be queued more
    than once, for example when the Watchdog re-queues a Task stuck in Pending.
    A Worker that pops the Task ID of a Task it can't claim drops it. `claim`
    then raises `TaskException`, usually because another Worker already
    claimed the Task, or `TaskChanged` if the two claims overlapped.
    """

    async def push(self, task_id: TaskId) -> None:
        """Adds a Task ID to the end of the Task Queue."""
        ...

    async def pop(self) -> TaskId:
        """Removes and returns the next Task ID, waiting until one arrives.

        Never returns without a Task ID. Cancel the call to stop waiting, or
        wrap it in `asyncio.timeout` to give up after a while. A cancelled call
        may still have removed a Task ID that it never returned. That Task stays
        Pending, and the Watchdog re-queues Tasks stuck in Pending (#14).
        """
        ...


class StateStore(Protocol):
    """The system of record for each Task's current state and Lease.

    Writes to an existing Task take a domain action, such as `Task.start` or
    `Task.retry`. The State Store loads the Task, applies the action, and saves
    the result only if the Task is still in the state it loaded: the same status
    and Retry count. If the action raises `TaskException`, nothing is written
    and the exception reaches the caller unchanged. A refused write changes
    nothing.

    Lease rules:

    - A Lease claim is exclusive: only one Worker can hold a Task's Lease.
    - The Attempt number is the Lease token. It is the Task's Retry count + 1
      at the time of the claim. Writes check it atomically, so a Worker that
      claims the same Task again can't write a result from a stale Attempt.
    - Only the Lease holder can extend a Lease. A Heartbeat from anyone else is
      refused.
    - Only the current Lease holder can change a Task's state after claiming
      it. While its Lease is valid, `transition` refuses with `TaskLeased`, so
      the Task can't change under the holder. A Lease is lost as soon as it
      expires, even if the Watchdog hasn't swept it yet.
    - A report from a Worker that lost its Lease is rejected, and the Task is
      unchanged.
    - Only the State Store's clock decides when a Lease expires (ADR 005).
      Callers pass the TTL as a duration and never compare times themselves.

    Tasks are never deleted, so a valid Lease always belongs to a stored Task.

    Crash Reports: every expired Lease has one Crash Report, and a late report
    is added to it. Either the Watchdog's sweep or the late report may arrive
    first. The methods for this come with #18.
    """

    async def add(self, task: Task) -> None:
        """Saves a new Task.

        Raises `TaskAlreadyExists` if a Task with the same Task ID is stored.
        """
        ...

    async def get(self, task_id: TaskId) -> Task:
        """Returns the stored Task.

        Raises `TaskNotFound` if there is none, and `TaskUnreadable` if its
        record can't be read.
        """
        ...

    async def claim(
        self, task_id: TaskId, worker_id: WorkerId, ttl: timedelta
    ) -> Lease:
        """Starts the Task and gives the Worker its Lease, in one atomic step.

        Applies `Task.start`, so it only succeeds while the Task is Pending.
        The Lease expires `ttl` after the claim unless a Heartbeat renews it.

        Raises `TaskChanged` if another write got there first, `TaskException`
        if the Task isn't Pending, `TaskNotFound` if there is no such Task, and
        `TaskUnreadable` if its record can't be read, and `ValueError` if `ttl`
        is under a millisecond. Nothing is written then.
        """
        ...

    async def heartbeat(self, lease: Lease, ttl: timedelta) -> None:
        """Renews the Lease so it expires `ttl` from now. Touches only the Lease.

        Raises `LeaseLost` if the Lease has expired, belongs to another Worker
        or is for a stale Attempt. Never raises `TaskNotFound`, because a valid
        Lease always belongs to a stored Task. Raises `ValueError`, and leaves
        the Lease as it was, if `ttl` is under a millisecond.
        """
        ...

    async def report_outcome(
        self, lease: Lease, outcome: Callable[[Task], None]
    ) -> None:
        """Applies the outcome and releases the Lease, in one atomic step.

        `outcome` is the domain action for the result, such as `Task.succeed`
        or `Task.fail`.

        Raises `LeaseLost` if the Lease has expired, belongs to another Worker
        or is for a stale Attempt. The Task is then unchanged. Never raises
        `TaskChanged` or `TaskNotFound`: while the Lease is valid, nothing else
        can change the Task, and Tasks are never deleted. A `TaskException` from
        `outcome` reaches the caller unchanged, and the Lease is kept.
        """
        ...

    async def transition(self, task_id: TaskId, action: Callable[[Task], None]) -> None:
        """Applies a domain action to a Task that no Worker holds a valid Lease on.

        Used by the Orchestrator Watchdog, for example with `Task.fail` on a
        Task whose Lease has expired, or with `Task.retry` and
        `Task.dead_letter`. The State Store checks for a valid Lease against its
        own clock, in the same atomic step as the write.

        Raises `TaskLeased` if a Worker holds a valid Lease on the Task,
        `TaskChanged` if another write got there first, and `TaskNotFound` if
        there is no such Task.
        """
        ...
