"""The limits of the audit log: the one line that says how many were left out, and the file that keeps the number."""

import resource
import signal

from vpc.root.audit import Audit
from vpc.root.auditlimit import Limit
from vpc.tests.fixtures.rootparts import clock  # noqa: F401


class Time:
    t = 0.0

    def now(self) -> float:
        return self.t


def test_a_flood_that_goes_on_gets_one_count_line_a_minute(tmp_path):
    time = Time()
    limit = Limit(tmp_path / "kept", 2, 60, time)
    for second in (0, 30, 31):                      # two lines written, one left out
        time.t = second
        limit.takes("listen")
    time.t = 60
    assert limit.owed() == 1                        # the line of second 0 has aged out
    assert [limit.takes("listen"), limit.takes("listen")] == [True, False]
    time.t = 90
    assert limit.owed() == 0                        # a line is free again, but this minute has had its count
    time.t = 120
    assert limit.owed() == 1


def test_a_write_that_the_disk_refuses_keeps_the_number_of_before(tmp_path):
    limit = Limit(tmp_path / "kept", 0, 60, Time())
    limit.takes("login_fail")
    before = resource.getrlimit(resource.RLIMIT_FSIZE)
    handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, before[1]))       # not one byte goes into a file
    try:
        limit.takes("login_fail")
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, before)
        signal.signal(signal.SIGXFSZ, handler)
    assert Limit(tmp_path / "kept", 0, 60, Time()).count == 1


def test_the_count_line_of_his_actions_keeps_their_shape(tmp_path, clock):  # noqa: F811
    """Contracts 16: the detail of `use` is {act, args, code?}, and the page shows nothing else of it."""
    audit = Audit(tmp_path / "log", "mercy", clock)
    for _ in range(305):
        audit.from_agent("use", {"act": "files.mkdir", "args": {"path": "/tmp/x"}}, "dev1")
    clock.set(61)
    audit.sweep()
    [last] = audit.rows(None, 1)["rows"]
    assert (last["ev"], last["detail"]) == ("use", {"act": "?", "args": {"left_out": "5 more were left out"}})


def test_a_flood_of_his_actions_hides_no_look(tmp_path, clock):  # noqa: F811
    """Who looks or listens has 300 lines a minute of its own, and its own line for what was above them."""
    audit = Audit(tmp_path / "log", "mercy", clock)
    for _ in range(305):
        audit.from_agent("use", {"act": "term.rename", "args": {}}, "noisy")
    looks = ["camera", "listen", "screen_open", "screen_close", "talk_open", "talk_close", "join_try"]
    for ev in looks:
        audit.from_agent(ev, {}, "watcher")
    assert [row["ev"] for row in audit.rows(None, len(looks))["rows"]] == looks[::-1]
    for _ in range(300):
        audit.from_agent("listen", {}, "watcher")
    clock.set(61)
    audit.sweep()
    said = {row["ev"]: row["detail"] for row in audit.rows(None, 2)["rows"]}
    assert said["listen"] == {"more": 7} and said["use"]["args"] == {"left_out": "5 more were left out"}
