"""Starts work in other processes at the same moment, so it really overlaps."""

import multiprocessing
from collections.abc import Iterator
from contextlib import contextmanager
from multiprocessing.pool import Pool
from multiprocessing.synchronize import Barrier

everyone_ready: Barrier


def _share_barrier(barrier: Barrier) -> None:
    """Runs once in each new process, because a barrier can't be sent with a job."""
    global everyone_ready
    everyone_ready = barrier


@contextmanager
def processes_that_start_together(count: int) -> Iterator[tuple[Pool, Barrier]]:
    """A pool of `count` processes. Each job calls `wait_for_everyone()` once it's
    ready, and this process waits on the barrier too, so nobody starts early and
    one process can't take two jobs."""
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(count + 1)
    with context.Pool(count, initializer=_share_barrier, initargs=(barrier,)) as pool:
        yield pool, barrier


def wait_for_everyone() -> None:
    everyone_ready.wait(timeout=30)
