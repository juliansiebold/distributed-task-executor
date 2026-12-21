"""The rules every Task Queue adapter must keep, as `ports.py` describes them.

To check an adapter, subclass `TaskQueueContract` in a test file and provide a
`connect` fixture.
"""

import asyncio
import multiprocessing
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from multiprocessing.synchronize import Barrier
from uuid import uuid4

import pytest

from distributed_task_executor.application.ports import TaskQueue
from distributed_task_executor.core.models import TaskId

# Opens a client of the Task Queue under test. It has to be picklable, because
# some tests call it in another process.
Connect = Callable[[], AbstractAsyncContextManager[TaskQueue]]


async def pop(queue: TaskQueue) -> TaskId:
    """Pops with a deadline, so an adapter that loses a Task ID fails instead of hanging."""
    return await asyncio.wait_for(queue.pop(), timeout=5)


def share_barrier(barrier: Barrier) -> None:
    """Runs once in each new process, because a barrier can't be sent with a job."""
    global everyone_ready
    everyone_ready = barrier


def pop_in_this_process(connect: Connect, count: int) -> list[TaskId]:
    async def pop_many() -> list[TaskId]:
        async with connect() as queue:
            everyone_ready.wait(timeout=30)
            return [await pop(queue) for _ in range(count)]

    return asyncio.run(pop_many())


class TaskQueueContract:
    async def test_task_ids_are_popped_in_the_order_they_were_pushed(self, connect: Connect):
        first, second, third = uuid4(), uuid4(), uuid4()

        async with connect() as queue:
            for task_id in (first, second, third):
                await queue.push(task_id)

            assert [await pop(queue) for _ in range(3)] == [first, second, third]

    async def test_pop_waits_until_a_task_id_arrives(self, connect: Connect):
        task_id = uuid4()

        async with connect() as queue, connect() as other_client:
            waiting = asyncio.create_task(queue.pop())
            # Longer than an adapter should wait in one go, so it has to keep trying.
            await asyncio.sleep(1.5)
            assert not waiting.done()

            await other_client.push(task_id)

            assert await asyncio.wait_for(waiting, timeout=5) == task_id

    async def test_a_task_id_pushed_twice_is_popped_twice(self, connect: Connect):
        task_id = uuid4()

        async with connect() as queue:
            await queue.push(task_id)
            await queue.push(task_id)

            assert [await pop(queue), await pop(queue)] == [task_id, task_id]

    async def test_the_queue_still_works_after_giving_up_on_a_pop(self, connect: Connect):
        first, second = uuid4(), uuid4()

        async with connect() as queue:
            with pytest.raises(TimeoutError):
                async with asyncio.timeout(0.2):
                    await queue.pop()
            await queue.push(first)
            await queue.push(second)

            # The cancelled pop may have taken the first Task ID, but no more than that.
            assert await pop(queue) in (first, second)

    async def test_processes_popping_at_once_never_get_the_same_entry(self, connect: Connect):
        task_ids = [uuid4() for _ in range(20)]

        # Two processes pop while this one pushes, as Workers and the API Listener do.
        # Nobody starts until all three are ready, so the pops really overlap and
        # one process can't take both jobs.
        context = multiprocessing.get_context("spawn")
        barrier = context.Barrier(3)
        with context.Pool(2, initializer=share_barrier, initargs=(barrier,)) as processes:
            results = [processes.apply_async(pop_in_this_process, (connect, 10)) for _ in range(2)]
            async with connect() as queue:
                await asyncio.to_thread(barrier.wait, 30)
                for task_id in task_ids:
                    await queue.push(task_id)
            popped = [await asyncio.to_thread(result.get, 30) for result in results]

        assert sorted(popped[0] + popped[1]) == sorted(task_ids)
