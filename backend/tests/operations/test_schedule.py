from datetime import datetime, time, timedelta

import pytest

from gobernar360.operations.schedule import Job, run_due, run_forever

START = datetime(2026, 12, 7, 10, 0)


def _minutes(count: float) -> datetime:
    return START + timedelta(minutes=count)


def test_what_is_often_runs_at_once_and_then_every_so_often():
    ran = []
    job = Job("Emails", lambda: ran.append(1), every=timedelta(minutes=1))

    for minutes in (0, 0.5, 1, 1.5, 2.5):
        run_due([job], _minutes(minutes))

    assert len(ran) == 3


def test_what_is_daily_runs_once_a_day_from_its_hour_on(caplog):
    caplog.set_level("INFO")
    ran = []
    job = Job("Backup", lambda: ran.append(1), daily_at=time(11, 0))

    run_due([job], _minutes(59))
    assert ran == []
    run_due([job], _minutes(60))
    run_due([job], _minutes(600))
    assert len(ran) == 1
    run_due([job], _minutes(60 + 24 * 60))
    assert len(ran) == 2
    assert caplog.messages == ["Backup: done."] * 2


def test_starting_after_its_hour_runs_it():
    ran = []

    run_due([Job("Backup", lambda: ran.append(1), daily_at=time(2, 0))], START)

    assert ran == [1]


def test_one_that_fails_is_told_tried_again_and_stops_no_other(caplog):
    outcomes = [RuntimeError("disk full"), None]
    ran = []

    def fail_once():
        outcome = outcomes.pop(0)
        if outcome:
            raise outcome

    daily = Job("Backup", fail_once, daily_at=time(2, 0))
    jobs = [daily, Job("Emails", lambda: ran.append(1), every=timedelta(seconds=10))]
    run_due(jobs, START)

    assert ran == [1]
    assert caplog.messages == ["Backup failed."]
    assert "disk full" in caplog.text
    run_due([daily], _minutes(14))
    assert len(outcomes) == 1
    run_due([daily], _minutes(15))
    assert outcomes == []
    assert daily.next_run == datetime(2026, 12, 8, 2, 0)


def test_it_goes_on_until_it_is_stopped():
    moments = iter([START, _minutes(1), _minutes(2)])
    ran, slept = [], []

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 3:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_forever(
            [Job("Emails", lambda: ran.append(1), every=timedelta(minutes=1))],
            lambda: next(moments),
            sleep,
        )

    assert (len(ran), slept) == (3, [5, 5, 5])
