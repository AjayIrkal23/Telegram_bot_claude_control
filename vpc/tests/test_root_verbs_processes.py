"""proc.signal_any, proc.protected, proc.nice_any: the right process or none."""

import asyncio
import os
import subprocess
import sys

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


THREADS = ("import threading, time\n"
           "for _ in range(3): threading.Thread(target=time.sleep, args=(300,), daemon=True).start()\n"
           "print(flush=True)\n"
           "time.sleep(300)\n")


@pytest.fixture
def threaded():
    """A program of the test's own with four threads, as almost every program of the desktop has more than one."""
    made = subprocess.Popen([sys.executable, "-c", THREADS], stdout=subprocess.PIPE, start_new_session=True)
    made.stdout.readline()
    yield made
    made.kill()
    made.wait()
    made.stdout.close()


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


@scenario
async def test_the_priority_is_that_of_every_thread(lab, threaded, free):
    """Linux keeps a priority for each thread: renice of the program's number alone lowers only its first one."""
    async with lab(record=False) as it:
        await it.verb("proc.nice_any", who(threaded, nice=19))
    tids = os.listdir(f"/proc/{threaded.pid}/task")
    assert len(tids) == 4 and {os.getpriority(os.PRIO_PROCESS, int(tid)) for tid in tids} == {19}


@pytest.mark.parametrize("err, code", [
    ("renice: failed to get priority for 9 (process ID): No such process\n", None),  # a thread ended meanwhile
    ("renice: failed to set priority for 7 (process ID): Permission denied\n", "failed"),
    ("", "failed"),
])
@scenario
async def test_a_thread_that_ended_meanwhile_is_no_failure(lab, child, free, err, code):
    async with lab(answers=[{"argv": ["renice"], "rc": 1, "err": err}]) as it:
        work = it.verb("proc.nice_any", who(child, nice=5))
        await (refused(work, code) if code else work)


@pytest.mark.parametrize("kind", ["child", "threaded"])
@scenario
async def test_no_priority_for_a_program_that_has_just_ended(lab, request, free, kind):
    """When every thread is gone nothing was changed, and "Done." would be wrong."""
    made = request.getfixturevalue(kind)
    gone = "".join(f"renice: failed to get priority for {tid} (process ID): No such process\n"
                   for tid in os.listdir(f"/proc/{made.pid}/task"))
    async with lab(answers=[{"argv": ["renice"], "rc": 1, "err": gone}]) as it:
        await refused(it.verb("proc.nice_any", who(made, nice=5)), "not_found")


@scenario
async def test_a_part_of_the_kernel_takes_no_signal(lab, child, free, tmp_path, monkeypatch):
    """Half of the rows on a server are threads of the kernel. They ignore it, so "Signal sent." says too much."""
    fields = ["S", "2", "0", "0", "0", "-1", str(0x208040), *["0"] * 12, "4242", "0"]  # the flags of kthreadd
    (tmp_path / str(child.pid)).mkdir()
    (tmp_path / str(child.pid) / "stat").write_text(f"{child.pid} (kworker/0:1) {' '.join(fields)}")
    monkeypatch.setattr(processes, "PROC", str(tmp_path))
    async with lab(record=False) as it:
        for act in ("proc.signal_any", "proc.protected"):
            error = await refused(it.verb(act, {"pid": child.pid, "start": 4242, "sig": "kill"}), "refused")
            assert "kernel" in error.msg
    assert child.poll() is None


@scenario
async def test_a_program_that_has_ended_and_only_stands_in_the_list(lab, free):
    """A zombie: whoever started it has not asked how it ended. Linux takes the signal and nothing happens."""
    ended = subprocess.Popen(["/bin/true"])

    def state() -> str:
        with open(f"/proc/{ended.pid}/stat") as file:
            return file.read().rsplit(")", 1)[1].split()[0]

    try:
        async with lab(record=False) as it:
            await it.settle(lambda: state() == "Z")
            await refused(it.verb("proc.signal_any", who(ended, sig="kill")), "not_found")
    finally:
        ended.wait()


@scenario
async def test_a_program_whose_first_thread_has_ended_can_still_be_ended(lab, free):
    """Linux shows it as Z too, but the others go on and take the signal."""
    code = ("import ctypes, threading, time\n"
            "threading.Thread(target=time.sleep, args=(300,)).start()\n"
            "ctypes.CDLL(None).syscall(60 if __import__('os').uname().machine == 'x86_64' else 93, 0)\n")
    made = subprocess.Popen([sys.executable, "-c", code], start_new_session=True)

    def state() -> bytes:
        return processes._fields(made.pid)[0]

    try:
        async with lab(record=False) as it:
            await it.settle(lambda: state() == b"Z")
            await it.verb("proc.signal_any", who(made, sig="kill"))
            assert await asyncio.to_thread(made.wait, 5) == -9
    finally:
        made.kill()
        made.wait()


def test_a_name_with_brackets_does_not_move_the_start(tmp_path, monkeypatch):
    """Field 2 of /proc/<pid>/stat is a name that any program may give itself."""
    (tmp_path / "7").mkdir()
    fields = ["S", "1", *["0"] * 17, "4242", "0"]
    (tmp_path / "7" / "stat").write_text(f"7 (a) S 1 (x)) {' '.join(fields)}")
    monkeypatch.setattr(processes, "PROC", str(tmp_path))
    assert processes.started(7) == 4242
