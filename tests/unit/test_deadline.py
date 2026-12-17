"""When a stage's time ends: by the processor time its thread uses, and at the latest by the clock."""

from __future__ import annotations

import time
from threading import Thread

import pytest

from semantic_diff_weaver.ast_diff.limits import CLOCK_PER_PROCESSOR_TIME, Deadline
from tests.conftest import PassingTime


def test_the_time_other_programs_take_is_not_the_stage_s(passing_time: PassingTime) -> None:
    deadline = Deadline(10.0)
    passing_time.work(9.0)
    passing_time.wait(15.0)
    assert not deadline.reached()
    passing_time.work(1.0)
    assert deadline.reached()
    assert deadline.reached()


def test_the_clock_ends_a_stage_that_waits_more_than_it_works(passing_time: PassingTime) -> None:
    deadline = Deadline(10.0)
    passing_time.work(1.0)
    passing_time.wait(10.0 * CLOCK_PER_PROCESSOR_TIME - 2.0)
    assert not deadline.reached()
    passing_time.wait(1.0)
    assert deadline.reached()
    assert deadline.reached()


def test_time_spent_and_no_time_at_all_are_both_over(passing_time: PassingTime) -> None:
    """Two reads of a clock inside one tick of it return the same value."""
    assert Deadline(0.0).reached()
    deadline = Deadline(2.0)
    assert not deadline.reached()
    passing_time.work(2.0)
    assert deadline.reached()


@pytest.mark.parametrize(
    ("worked", "waited", "left"),
    [
        # Nearly all of it spent, so the end is put off.
        (9.5, 0.0, 1.5),
        # More left than is asked for, so it stays, on a busy machine too.
        (2.0, 0.0, 8.0),
        (2.0, 9.0, 8.0),
    ],
)
def test_the_end_is_put_off_to_leave_the_time_asked_for(
    worked: float, waited: float, left: float, passing_time: PassingTime
) -> None:
    deadline = Deadline(10.0)
    passing_time.work(worked)
    passing_time.wait(waited)
    deadline.leave(1.5)
    passing_time.work(left - 0.25)
    assert not deadline.reached()
    passing_time.work(0.25)
    assert deadline.reached()


def test_the_end_by_the_clock_is_put_off_as_long_by_the_clock(passing_time: PassingTime) -> None:
    deadline = Deadline(10.0)
    passing_time.wait(10.0 * CLOCK_PER_PROCESSOR_TIME)
    deadline.leave(1.5)
    passing_time.wait(1.5 * CLOCK_PER_PROCESSOR_TIME - 0.25)
    assert not deadline.reached()
    passing_time.wait(0.25)
    assert deadline.reached()


def test_the_processor_time_is_read_only_when_the_clock_says_it_may_be_spent(
    passing_time: PassingTime,
) -> None:
    """A deadline is asked at every node read, and reading a thread's processor time takes ten
    times as long as reading the clock."""
    deadline = Deadline(16.0)
    set_out = passing_time.processor_reads
    # A quiet machine: all the time is the thread's, up to the last instant.
    for _ in range(15 * 64):
        passing_time.work(1 / 64)
        assert not deadline.reached()
    assert passing_time.processor_reads == set_out
    # A busy one, where it waits as long as it works.
    deadline = Deadline(16.0)
    set_out, checks = passing_time.processor_reads, 0
    while not deadline.reached():
        passing_time.work(1 / 64)
        passing_time.wait(1 / 64)
        checks += 1
    assert checks == 16 * 64
    assert passing_time.processor_reads - set_out < 20


def test_the_clocks_of_this_platform_end_it() -> None:
    """What another thread of the host works is not counted, and a thread that does not stop ends
    on one clock or the other."""

    def work_until(end: float) -> None:
        while time.monotonic() < end:
            pass

    clock = time.monotonic()
    deadline = Deadline(1.0)
    other = Thread(target=work_until, args=(clock + 1.1,))
    other.start()
    other.join()
    # A machine that stops for two seconds ends it by the clock.
    assert not deadline.reached() or time.monotonic() - clock >= CLOCK_PER_PROCESSOR_TIME
    clock, processor = time.monotonic(), time.thread_time()
    deadline = Deadline(0.2)
    while not deadline.reached():
        pass
    assert (
        time.thread_time() - processor >= 0.2
        or time.monotonic() - clock >= 0.2 * CLOCK_PER_PROCESSOR_TIME
    )
