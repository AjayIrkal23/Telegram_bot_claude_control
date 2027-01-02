"""The second tap (contracts 26.4): a mark says ok once, for 60 s, for the button that it was made for."""
import re

from marks import MARKS, Marks, boottime


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def test_a_mark_works_once_and_then_says_used_for_a_minute():
    clock = Clock()
    marks = Marks(clock=clock)
    mark = marks.new("y", "laptop", "api")
    assert re.fullmatch(r"[A-Za-z0-9_-]{8}", mark) and mark != marks.new("y", "laptop", "api")
    assert marks.take(mark, "y", "laptop", "api") == "ok"
    assert marks.take(mark, "y", "laptop", "api") == "used"
    clock.now += 59
    assert marks.take(mark, "y", "laptop", "api") == "used"
    clock.now += 2
    assert marks.take(mark, "y", "laptop", "api") == "unknown"


def test_a_mark_is_old_after_60_seconds_and_belongs_to_its_button():
    clock = Clock()
    marks = Marks(clock=clock)
    mark = marks.new("y", "laptop", "api")
    assert marks.take(mark, "y", "laptop", "web") == "unknown" and marks.take(mark, "vk", "laptop") == "unknown"
    clock.now += 59
    assert marks.take(mark, "y", "laptop", "api") == "ok"        # the wrong buttons took nothing from it
    old = marks.new("so", "laptop")
    clock.now += 61
    assert marks.take(old, "so", "laptop") == "unknown" and marks.take("nothing0", "so", "laptop") == "unknown"


def test_old_marks_do_not_pile_up_and_the_clock_counts_sleep():
    clock = Clock()
    marks = Marks(clock=clock)
    for _ in range(100):
        marks.new("y")
    clock.now += 200
    marks.new("y")
    assert len(marks.kept) == 1
    assert MARKS.take(MARKS.new("y", "a"), "y", "a") == "ok" and boottime() > 0
