"""Work a request starts and does not wait for."""

from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends


def after_commit() -> Iterator[list[Callable[[], None]]]:
    """Jobs to run once the request's transaction has committed.

    FastAPI's background tasks run before the dependencies that yield are closed, so before
    `get_db` commits and a job would not see what the request flushed. This dependency has to
    come before the one that opens the transaction in a route's parameters: they are closed
    in reverse order. A request that fails runs nothing.
    """
    jobs: list[Callable[[], None]] = []
    yield jobs
    for job in jobs:
        job()


AfterCommit = Annotated[list[Callable[[], None]], Depends(after_commit)]
