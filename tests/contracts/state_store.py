"""The rules every State Store adapter must keep, as `ports.py` describes them.

To check an adapter, subclass `StateStoreContract` in a test file and provide
two fixtures: `connect`, and `break_record`, which stores a record for a Task ID
that this adapter can't read.
"""

import asyncio
from datetime import timedelta
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from uuid import uuid4

import pytest

from contracts.processes import processes_that_start_together, wait_for_everyone
from distributed_task_executor.application.ports import (
    Lease,
    LeaseLost,
    StateStore,
    TaskChanged,
    TaskAlreadyExists,
    TaskNotFound,
    TaskUnreadable,
)
from distributed_task_executor.core.models import Task, TaskId, TaskPayload
from distributed_task_executor.core.task_state import PendingState, RunningState, TaskException

# Opens a client of the State Store under test. It has to be picklable, because
# some tests call it in another process.
Connect = Callable[[], AbstractAsyncContextManager[StateStore]]
BreakRecord = Callable[[TaskId], Awaitable[None]]

TTL = timedelta(seconds=10)
# Lease timing, with the wide margins ADR 005 asks for: a Lease is expected to
# have expired only after twice its TTL, and a Heartbeat comes every fifth of it.
SHORT_TTL = timedelta(milliseconds=500)


def new_task() -> Task:
    return Task(payload=TaskPayload(delay_seconds=5), retry_limit=3)


def new_task_like(task: Task) -> Task:
    """The same Task as it was when it was created: Pending, with no Retries."""
    return Task.rehydrate(
        state=PendingState(), task_id=task.task_id, payload=task.payload,
        retry_count=0, retry_limit=task.retry_limit)


def assert_same_task(actual: Task, expected: Task) -> None:
    assert (type(actual.state), actual.task_id, actual.payload, actual.retry_count, actual.retry_limit) == (
        type(expected.state), expected.task_id, expected.payload, expected.retry_count, expected.retry_limit)


def claim_all_in_this_process(connect: Connect, task_ids: list[TaskId], worker_id: str) -> list[TaskId]:
    """Tries to claim every Task, and returns the Task IDs it got a Lease for."""
    async def claim_all() -> list[TaskId]:
        claimed = []
        async with connect() as store:
            wait_for_everyone()
            for task_id in task_ids:
                try:
                    claimed.append((await store.claim(task_id, worker_id, TTL)).task_id)
                except (TaskException, TaskChanged):
                    pass  # The other Worker got there first.
        return claimed

    return asyncio.run(claim_all())


class StateStoreContract:
    async def test_a_task_that_was_added_can_be_read_back(self, connect: Connect):
        task = new_task()

        async with connect() as store, connect() as other_client:
            await store.add(task)

            assert_same_task(await other_client.get(task.task_id), task)

    async def test_adding_a_task_id_that_is_stored_already_is_refused(self, connect: Connect):
        task = new_task()

        async with connect() as store:
            await store.add(task)
            task.start()

            with pytest.raises(TaskAlreadyExists):
                await store.add(task)
            assert_same_task(await store.get(task.task_id), new_task_like(task))

    async def test_reading_a_task_id_that_is_not_stored_raises(self, connect: Connect):
        async with connect() as store:
            with pytest.raises(TaskNotFound):
                await store.get(uuid4())

    async def test_reading_a_record_that_cannot_be_read_raises(
        self, connect: Connect, break_record: BreakRecord
    ):
        task_id = uuid4()
        await break_record(task_id)

        async with connect() as store:
            with pytest.raises(TaskUnreadable):
                await store.get(task_id)

    async def test_claiming_starts_the_task_and_gives_the_worker_its_lease(self, connect: Connect):
        task = new_task()

        async with connect() as store:
            await store.add(task)

            lease = await store.claim(task.task_id, "worker-1", TTL)

            assert lease == Lease(task_id=task.task_id, worker_id="worker-1", attempt=1)
            assert type((await store.get(task.task_id)).state) is RunningState

    async def test_the_attempt_number_is_one_more_than_the_retry_count(self, connect: Connect):
        task = Task.rehydrate(
            state=PendingState(), task_id=uuid4(), payload=TaskPayload(delay_seconds=5),
            retry_count=2, retry_limit=3)

        async with connect() as store:
            await store.add(task)

            assert (await store.claim(task.task_id, "worker-1", TTL)).attempt == 3

    async def test_a_task_that_is_not_pending_cannot_be_claimed(self, connect: Connect):
        task = new_task()

        async with connect() as store:
            await store.add(task)
            await store.claim(task.task_id, "worker-1", TTL)

            with pytest.raises(TaskException):
                await store.claim(task.task_id, "worker-2", TTL)

    async def test_claiming_a_task_id_that_is_not_stored_raises(self, connect: Connect):
        async with connect() as store:
            with pytest.raises(TaskNotFound):
                await store.claim(uuid4(), "worker-1", TTL)

    async def test_claiming_a_record_that_cannot_be_read_raises_and_writes_nothing(
        self, connect: Connect, break_record: BreakRecord
    ):
        task_id = uuid4()
        await break_record(task_id)

        async with connect() as store:
            with pytest.raises(TaskUnreadable):
                await store.claim(task_id, "worker-1", TTL)
            with pytest.raises(TaskUnreadable):
                await store.get(task_id)
            with pytest.raises(LeaseLost):
                await store.heartbeat(Lease(task_id=task_id, worker_id="worker-1", attempt=1), TTL)

    async def test_when_two_workers_claim_the_same_task_only_one_gets_the_lease(
        self, connect: Connect
    ):
        tasks = [new_task() for _ in range(20)]
        task_ids = [task.task_id for task in tasks]
        async with connect() as store:
            for task in tasks:
                await store.add(task)

        # Two Workers in separate processes claim the same Tasks in the same order.
        with processes_that_start_together(2) as (processes, barrier):
            results = [
                processes.apply_async(claim_all_in_this_process, (connect, task_ids, worker_id))
                for worker_id in ("worker-1", "worker-2")
            ]
            await asyncio.to_thread(barrier.wait, 30)
            first, second = [await asyncio.to_thread(result.get, 30) for result in results]

        assert set(first).isdisjoint(second)
        assert sorted(first + second) == sorted(task_ids)

    async def test_a_lease_expires_without_heartbeats(self, connect: Connect):
        task = new_task()

        async with connect() as store:
            await store.add(task)
            lease = await store.claim(task.task_id, "worker-1", SHORT_TTL)
            await asyncio.sleep(2 * SHORT_TTL.total_seconds())

            with pytest.raises(LeaseLost):
                await store.heartbeat(lease, SHORT_TTL)

    async def test_heartbeats_keep_a_lease_valid(self, connect: Connect):
        task = new_task()

        async with connect() as store:
            await store.add(task)
            lease = await store.claim(task.task_id, "worker-1", SHORT_TTL)
            for _ in range(10):  # Together twice the TTL, so only the Heartbeats keep it.
                await asyncio.sleep(SHORT_TTL.total_seconds() / 5)
                await store.heartbeat(lease, SHORT_TTL)

    @pytest.mark.parametrize(
        "worker_id, attempt", [("worker-2", 1), ("worker-1", 2)], ids=["another Worker", "another Attempt"])
    async def test_only_the_lease_holder_can_send_a_heartbeat(
        self, connect: Connect, worker_id: str, attempt: int
    ):
        task = new_task()

        async with connect() as store:
            await store.add(task)
            await store.claim(task.task_id, "worker-1", TTL)

            with pytest.raises(LeaseLost):
                await store.heartbeat(Lease(task_id=task.task_id, worker_id=worker_id, attempt=attempt), TTL)

    async def test_a_heartbeat_for_a_task_id_that_is_not_stored_is_refused(self, connect: Connect):
        async with connect() as store:
            with pytest.raises(LeaseLost):
                await store.heartbeat(Lease(task_id=uuid4(), worker_id="worker-1", attempt=1), TTL)

    @pytest.mark.parametrize("ttl", [timedelta(microseconds=500), timedelta(0), -TTL], ids=["under 1 ms", "zero", "negative"])
    async def test_claiming_with_a_ttl_under_a_millisecond_is_refused_and_writes_nothing(
        self, connect: Connect, ttl: timedelta
    ):
        task = new_task()

        async with connect() as store:
            await store.add(task)
            with pytest.raises(ValueError):
                await store.claim(task.task_id, "worker-1", ttl)

            assert isinstance((await store.get(task.task_id)).state, PendingState)
            with pytest.raises(LeaseLost):
                await store.heartbeat(Lease(task_id=task.task_id, worker_id="worker-1", attempt=1), TTL)

    @pytest.mark.parametrize("ttl", [timedelta(microseconds=500), timedelta(0), -TTL], ids=["under 1 ms", "zero", "negative"])
    async def test_a_heartbeat_with_a_ttl_under_a_millisecond_is_refused_and_keeps_the_lease(
        self, connect: Connect, ttl: timedelta
    ):
        task = new_task()

        async with connect() as store:
            await store.add(task)
            lease = await store.claim(task.task_id, "worker-1", TTL)
            with pytest.raises(ValueError):
                await store.heartbeat(lease, ttl)

            await store.heartbeat(lease, TTL)  # Still held.
