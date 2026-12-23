"""The State Store on Redis, which is fakeredis in server mode for now (ADR 001)."""

from datetime import timedelta

from redis.asyncio import Redis
from redis.exceptions import WatchError

from distributed_task_executor.adapters.task_mapper import (
    InvalidTaskRecord,
    task_from_record,
    task_to_record,
)
from distributed_task_executor.application.ports import (
    Lease,
    LeaseLost,
    TaskAlreadyExists,
    TaskChanged,
    TaskNotFound,
    TaskUnreadable,
    WorkerId,
)
from distributed_task_executor.core.models import Task, TaskId


def task_key(task_id: TaskId) -> str:
    return f"task:{task_id}"


def lease_key(task_id: TaskId) -> str:
    return f"lease:{task_id}"


def lease_value(lease: Lease) -> str:
    """What the Lease key holds, so a write can check who holds the Lease, for which Attempt."""
    return f"{lease.attempt}:{lease.worker_id}"


def milliseconds(ttl: timedelta) -> int:
    """The TTL as Redis takes it. Redis would delete the key for 0 or less, so refuse that."""
    if ttl < timedelta(milliseconds=1):
        raise ValueError(f"A Lease needs a TTL of at least a millisecond, not {ttl}.")
    return ttl // timedelta(milliseconds=1)


def read_task(task_id: TaskId, record: bytes | None) -> Task:
    if record is None:
        raise TaskNotFound(f"No Task is stored under {task_id}.")
    try:
        return task_from_record(record.decode())
    except (UnicodeDecodeError, InvalidTaskRecord) as error:
        raise TaskUnreadable(f"The Task stored under {task_id} can't be read: {error}") from error


class RedisStateStore:
    def __init__(self, client: Redis) -> None:
        self._client = client

    async def add(self, task: Task) -> None:
        # NX: only if nothing is stored under this key yet.
        if not await self._client.set(task_key(task.task_id), task_to_record(task), nx=True):
            raise TaskAlreadyExists(f"A Task is already stored under {task.task_id}.")

    async def get(self, task_id: TaskId) -> Task:
        return read_task(task_id, await self._client.get(task_key(task_id)))

    async def claim(self, task_id: TaskId, worker_id: WorkerId, ttl: timedelta) -> Lease:
        key = task_key(task_id)
        # Checked before anything is written: Redis doesn't undo the Task's SET
        # if the Lease's SET fails inside the same transaction.
        px = milliseconds(ttl)
        async with self._client.pipeline() as transaction:
            # If anyone writes the Task between this WATCH and EXEC, EXEC writes nothing.
            await transaction.watch(key)
            task = read_task(task_id, await transaction.get(key))
            task.start()
            lease = Lease(task_id=task_id, worker_id=worker_id, attempt=task.retry_count + 1)

            transaction.multi()
            transaction.set(key, task_to_record(task))
            # The server removes the Lease key when the TTL runs out (ADR 005).
            transaction.set(lease_key(task_id), lease_value(lease), px=px)
            try:
                await transaction.execute()
            except WatchError as error:
                raise TaskChanged(f"The Task {task_id} changed while it was being claimed.") from error
        return lease

    async def heartbeat(self, lease: Lease, ttl: timedelta) -> None:
        key = lease_key(lease.task_id)
        px = milliseconds(ttl)
        lost = LeaseLost(f"{lease.worker_id} no longer holds the Lease for Attempt {lease.attempt}.")
        async with self._client.pipeline() as transaction:
            await transaction.watch(key)
            if await transaction.get(key) != lease_value(lease).encode():
                raise lost
            transaction.multi()
            transaction.pexpire(key, px)
            try:
                [renewed] = await transaction.execute()
            except WatchError as error:
                raise lost from error  # Another claim took the Lease, or it expired.
        if not renewed:  # It expired after the check.
            raise lost
