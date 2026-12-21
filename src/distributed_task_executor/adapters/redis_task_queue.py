"""The Task Queue on Redis, which is fakeredis in server mode for now (ADR 001)."""

from uuid import UUID

from redis.asyncio import Redis

from distributed_task_executor.core.models import TaskId

QUEUE_KEY = "task-queue"

# How long one wait on the server lasts. If a client cancels its pop or dies, the
# server can still hand it a Task ID until this runs out, so keep it short.
WAIT_SECONDS = 1


class RedisTaskQueue:
    def __init__(self, client: Redis) -> None:
        self._client = client

    async def push(self, task_id: TaskId) -> None:
        await self._client.lpush(QUEUE_KEY, str(task_id))

    async def pop(self) -> TaskId:
        popped = None
        while popped is None:
            popped = await self._client.brpop([QUEUE_KEY], timeout=WAIT_SECONDS)
        # BRPOP can wait on several lists, so it also returns the key it popped from.
        _key, task_id = popped
        return UUID(task_id.decode())
