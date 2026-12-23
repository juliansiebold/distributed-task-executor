from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from functools import partial

import pytest
from redis.asyncio import Redis

from contracts.state_store import BreakRecord, Connect, StateStoreContract
from distributed_task_executor.adapters.redis_state_store import RedisStateStore, task_key
from distributed_task_executor.core.models import TaskId
from fakeredis_server import fakeredis_server


@asynccontextmanager
async def open_store(port: int) -> AsyncIterator[RedisStateStore]:
    async with Redis(host="127.0.0.1", port=port) as client:
        yield RedisStateStore(client)


@pytest.fixture
def port() -> Iterator[int]:
    with fakeredis_server() as port:
        yield port


@pytest.fixture
def connect(port: int) -> Connect:
    return partial(open_store, port)


def unknown_status(task_id: TaskId) -> bytes:
    """A status this version doesn't know, as a newer version might write."""
    record = f'{{"task_id": "{task_id}", "status": "Paused", "payload": {{"delay_seconds": 5}}, '
    record += '"retry_count": 0, "retry_limit": 3}'
    return record.encode()


def not_utf8(task_id: TaskId) -> bytes:
    """Bytes that aren't text at all, as a bug might write."""
    return b"\xff\xfe"


@pytest.fixture(params=[unknown_status, not_utf8], ids=lambda make: make.__name__)
def break_record(port: int, request: pytest.FixtureRequest) -> BreakRecord:
    async def store_unreadable_record(task_id: TaskId) -> None:
        async with Redis(host="127.0.0.1", port=port) as client:
            await client.set(task_key(task_id), request.param(task_id))

    return store_unreadable_record


class TestRedisStateStore(StateStoreContract):
    pass
