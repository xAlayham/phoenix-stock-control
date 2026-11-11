"""Helpers for tests that run several real transactions at the same moment."""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from app.errors import AppError


def run_in_parallel(workers: int, task: Callable[[int], None]) -> None:
    """Run task(0..workers-1) in threads that all start at the same moment."""
    start = threading.Barrier(workers)

    def run(worker: int) -> None:
        start.wait()
        task(worker)

    with ThreadPoolExecutor(workers) as pool:
        # list() re-raises any exception from a worker
        list(pool.map(run, range(workers)))


def outcome_of(error: Exception) -> str:
    """Our error code for an AppError, otherwise the exception's class name."""
    return error.code if isinstance(error, AppError) else type(error).__name__
