"""What an installation does by itself: deliver what is queued, all the time, and the daily work."""

import logging
import time as clock
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta

logger = logging.getLogger(__name__)

# How long after failing a daily job is tried again.
RETRY_AFTER = timedelta(minutes=15)


@dataclass
class Job:
    """Something to run every so often, or once a day from an hour on."""

    name: str
    run: Callable[[], object]
    every: timedelta | None = None
    daily_at: time | None = None
    next_run: datetime | None = None

    def is_due(self, now: datetime) -> bool:
        if self.next_run is None:
            # Just started. A daily one whose hour has passed is run: it may not have been, and
            # all of them can be repeated.
            return self.daily_at is None or now.time() >= self.daily_at
        return now >= self.next_run

    def _following(self, now: datetime) -> datetime:
        if self.daily_at is None:
            return now + self.every
        return datetime.combine(now.date() + timedelta(days=1), self.daily_at, now.tzinfo)

    def work(self, now: datetime) -> None:
        """One that fails is told and does not stop the others."""
        try:
            self.run()
        except Exception:
            logger.exception("%s failed.", self.name)
            self.next_run = now + min(RETRY_AFTER, self.every or RETRY_AFTER)
        else:
            self.next_run = self._following(now)
            if self.daily_at is not None:
                logger.info("%s: done.", self.name)


def run_due(jobs: list[Job], now: datetime) -> None:
    for job in jobs:
        if job.is_due(now):
            job.work(now)


def run_forever(
    jobs: list[Job],
    now: Callable[[], datetime],
    sleep: Callable[[float], None] = clock.sleep,
    seconds: float = 5,
) -> None:
    while True:
        run_due(jobs, now())
        sleep(seconds)
