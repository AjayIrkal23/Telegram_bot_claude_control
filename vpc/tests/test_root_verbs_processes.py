"""proc.signal_any, proc.protected, proc.nice_any: the right process or none."""

import asyncio
import os
import subprocess

import pytest

from vpc.common import protect
from vpc.root.verbs import processes
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


@pytest.fixture
def child():
    """A program of the test's own."""
    made = subprocess.Popen(["sleep", "300"], start_new_session=True)
    yield made
    made.kill()
    made.wait()


@pytest.fixture
def free(monkeypatch):
    """What protect says about every process; it has tests of its own."""
    said = {}
    monkeypatch.setattr(protect, "check_pid", lambda pid, pc: said.get("answer"))
    return said


def who(child, **more) -> dict:
    return {"pid": child.pid, "start": processes.started(child.pid), **more}


@scenario
async def test_the_signal_goes_to_the_process_itself(lab, child, free):
    async with lab(record=False) as it:
        await it.verb("proc.signal_any", who(child, sig="term"))
        assert await asyncio.to_thread(child.wait, 5) == -15


@scenario
async def test_force_is_kill(lab, child, free):
    async with lab(record=False) as it:
        await it.verb("proc.signal_any", who(child, sig="kill"))
        assert await asyncio.to_thread(child.wait, 5) == -9


@scenario
async def test_in_test_mode_nothing_ends(lab, child, free):
    async with lab() as it:
        await it.verb("proc.signal_any", who(child, sig="kill"))
        assert it.argvs() == [["kill", "-s", "KILL", "--", str(child.pid)]] and child.poll() is None


@scenario
async def test_a_number_that_another_process_has_now(lab, child, free):
    async with lab(record=False) as it:
        args = who(child, sig="kill")
        before = os.getpriority(os.PRIO_PROCESS, child.pid)  # zsh starts what runs in the background at 5
        for act, more in (("proc.signal_any", {"sig": "kill"}), ("proc.nice_any", {"nice": before + 3})):
            await refused(it.verb(act, {"pid": args["pid"], "start": args["start"] + 1, **more}), "not_found")
        assert child.poll() is None and os.getpriority(os.PRIO_PROCESS, child.pid) == before


@pytest.mark.parametrize("pid", [0, -1, -4711, 2**22 + 5, 2**40])
@scenario
async def test_numbers_that_mean_more_than_one_process_or_none(lab, free, pid):
    """For kill and renice, 0 and -1 would be a whole group or everything."""
    async with lab() as it:
        await refused(it.verb("proc.signal_any", {"pid": pid, "start": 1, "sig": "term"}), "not_found")
        await refused(it.verb("proc.nice_any", {"pid": pid, "start": 1, "nice": 5}), "not_found")
        assert it.argvs() == []


@scenario
async def test_what_is_protected(lab, child, free):
    async with lab(record=False) as it:
        args = who(child, sig="term")
        free["answer"] = ("danger", "The desktop ends.")
        error = await refused(it.verb("proc.signal_any", args), "need_danger")
        assert error.extra == {"why": "The desktop ends.", "act": "proc.protected", "args": args}
        free["answer"] = ("refuse", "The app itself hangs on this.")
        for act in ("proc.signal_any", "proc.protected"):
            assert (await refused(it.verb(act, args), "refused")).msg == "The app itself hangs on this."
        assert child.poll() is None
        free["answer"] = ("danger", "The desktop ends.")
        await it.verb("proc.protected", args)
        assert await asyncio.to_thread(child.wait, 5) == -15


@scenario
async def test_pid_1_by_no_action(lab):
    async with lab() as it:
        for act in ("proc.signal_any", "proc.protected"):
            await refused(it.verb(act, {"pid": 1, "start": processes.started(1), "sig": "kill"}), "refused")
        assert it.argvs() == []


@scenario
async def test_priority(lab, child, free):
    async with lab() as it:
        await it.verb("proc.nice_any", who(child, nice=-5))
        assert it.argvs() == [["renice", "-n", "-5", "-p", str(child.pid)]]
    async with lab(record=False) as it:
        await it.verb("proc.nice_any", who(child, nice=19))  # the only one a user may set from any other
        assert os.getpriority(os.PRIO_PROCESS, child.pid) == 19


def test_a_name_with_brackets_does_not_move_the_start(tmp_path, monkeypatch):
    """Field 2 of /proc/<pid>/stat is a name that any program may give itself."""
    (tmp_path / "7").mkdir()
    fields = ["S", "1", *["0"] * 17, "4242", "0"]
    (tmp_path / "7" / "stat").write_text(f"7 (a) S 1 (x)) {' '.join(fields)}")
    monkeypatch.setattr(processes, "PROC", str(tmp_path))
    assert processes.started(7) == 4242
