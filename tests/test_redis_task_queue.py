from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from functools import partial

import pytest
from redis.asyncio import Redis

from contracts.task_queue import Connect, TaskQueueContract
from distributed_task_executor.adapters.redis_task_queue import RedisTaskQueue
from fakeredis_server import fakeredis_server


@asynccontextmanager
async def open_queue(port: int) -> AsyncIterator[RedisTaskQueue]:
    async with Redis(host="127.0.0.1", port=port) as client:
        yield RedisTaskQueue(client)


@pytest.fixture
def connect() -> Iterator[Connect]:
    # A server per test, because a cancelled pop can still take a Task ID from
    # the server for a moment, and that must not reach the next test.
    with fakeredis_server() as port:
        yield partial(open_queue, port)


class TestRedisTaskQueue(TaskQueueContract):
    pass
