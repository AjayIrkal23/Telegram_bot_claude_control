"""Programs as Linux really has them: with several threads, ended but not collected, replaced by another through exec,
kept by the systemd of another user. What is signalled or slowed down here was started here."""
import asyncio
import os
import subprocess
import sys
import time

import pytest

from vpc.agent.system import procinfo, procs, signals, sysfs
from vpc.common import protect
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx, process

THREADS = ("import threading, time\n"
           "for _ in range(3): threading.Thread(target=time.sleep, args=(60,), daemon=True).start()\n"
           "print('up', flush=True)\ntime.sleep(60)\n")


def args_of(program, **more):
    return {"pid": program.pid, "start": signals.started(program.pid)} | more


@pytest.fixture
def busy():
    """A program with four threads."""
    program = subprocess.Popen([sys.executable, "-c", THREADS], stdout=subprocess.PIPE)
    program.stdout.readline()
    yield program
    program.kill()
    program.wait()
    program.stdout.close()


def priorities(program) -> dict[int, int]:
    return {int(t): os.getpriority(os.PRIO_PROCESS, int(t)) for t in os.listdir(f"/proc/{program.pid}/task")}


OWN = os.getpriority(os.PRIO_PROCESS, 0)            # the checks may run with a lower priority themselves


def test_a_lower_priority_reaches_every_thread_of_the_program(busy):
    asyncio.run(signals.nice(FakeCtx(), args_of(busy, nice=OWN + 2)))
    assert list(priorities(busy).values()) == [OWN + 2] * 4


def test_a_thread_that_is_lower_already_stays_there(busy):
    low = max(priorities(busy))
    os.setpriority(os.PRIO_PROCESS, low, OWN + 4)
    asyncio.run(signals.nice(FakeCtx(), args_of(busy, nice=OWN + 2)))
    assert priorities(busy)[low] == OWN + 4 and sorted(priorities(busy).values()) == [OWN + 2] * 3 + [OWN + 4]


def test_the_disk_class_reaches_every_thread_and_one_that_ended_does_not_matter(busy):
    ctx = FakeCtx(runs=[(["ionice"], "")])
    asyncio.run(signals.ionice(ctx, args_of(busy, **{"class": "idle"})))
    first, others = ctx.ran
    assert first == ["ionice", "-c", "3", "-p", str(busy.pid)]
    assert others[:5] == ["ionice", "-t", "-c", "3", "-p"]
    assert {int(t) for t in others[5:]} == set(priorities(busy)) - {busy.pid}


def test_a_program_that_has_ended_but_was_not_collected_takes_no_signal():
    program = subprocess.Popen(["/usr/bin/true"])
    try:
        for _ in range(200):
            with open(f"/proc/{program.pid}/stat", "rb") as file:
                if file.read().rsplit(b")", 1)[1].split()[0] == b"Z":
                    break
            time.sleep(0.01)
        with pytest.raises(VpcError) as error:
            asyncio.run(signals.signal_(FakeCtx(), args_of(program, sig="kill")))
        assert error.value.code == "not_found" and "ended" in error.value.msg
    finally:
        program.wait()


# the list

@pytest.fixture
def box(tmp_path, monkeypatch):
    """A tree like /proc, and the clock by which what is known of a program grows old."""
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path))
    now = [100.0]
    monkeypatch.setattr(procs, "SAMPLER", procs.sampler(lambda: now[0], lambda s: now.__setitem__(0, now[0] + s)))
    monkeypatch.setattr(procinfo.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(protect, "docker_names", lambda: {})
    procs.forget()
    process(tmp_path, 1, "systemd", ["/sbin/init"], "/init.scope", ppid=0, rss=100)
    yield tmp_path, now
    procs.forget()


def row(box, pid, ctx=None):
    box[1][0] += 2
    found = asyncio.run(procs.read(ctx or FakeCtx(), {"sort": "mem"}))["rows"]
    return next(one for one in found if one["pid"] == pid)


def test_a_program_that_replaced_itself_is_shown_as_what_it_is_now(box):
    """`bash run.sh` that ends in `exec node server.js` keeps its number and its start."""
    process(box[0], 70, "bash", ["bash", "run.sh"], ppid=1, rss=9)
    assert row(box, 70)["name"] == "bash"
    process(box[0], 70, "node", ["node", "server.js"], ppid=1, rss=9)
    assert row(box, 70)["name"] == "node" and row(box, 70)["cmd"] == "node server.js"


def test_a_program_that_was_moved_to_a_unit_of_its_own_shows_it_within_half_a_minute(box):
    home = "/user.slice/user-1000.slice"
    process(box[0], 70, "app", ["app"], f"{home}/session-2.scope", ppid=1, rss=9)
    assert row(box, 70)["unit"] == "session-2.scope"
    process(box[0], 70, "app", ["app"], f"{home}/user@1000.service/app.slice/app-x.scope", ppid=1, rss=9)
    box[1][0] += procinfo._INFO_FOR
    assert row(box, 70)["unit"] == "app-x.scope"


def test_the_service_of_another_user_is_not_taken_for_the_owners_own(box):
    """The login screen runs a PipeWire too. "Stop its service instead" there would stop the owner's."""
    me = os.getuid()
    asked = [(["systemctl", "--user", "show"], "Id=pipewire.service\nRestart=on-failure\n")]
    for pid, uid in ((71, me), (72, me + 1)):
        process(box[0], pid, "pipewire", ["pipewire"], ppid=1, rss=9,
                cgroup=f"/user.slice/user-{uid}.slice/user@{uid}.service/session.slice/pipewire.service")
    ctx = FakeCtx(runs=asked)
    assert row(box, 71, ctx)["service"] == {"unit": "pipewire.service", "user": True}
    assert "service" not in row(box, 72, ctx) and row(box, 72, ctx)["unit"] == "pipewire.service"


def test_a_sort_that_is_no_text_is_a_bad_question(box):
    with pytest.raises(VpcError) as error:
        asyncio.run(procs.read(FakeCtx(), {"sort": []}))
    assert error.value.code == "bad_args"


def test_a_program_that_rests_is_read_every_third_look_and_a_busy_one_at_every_look(box, monkeypatch):
    """Writing /proc/<pid>/stat is what the page costs, and most programs only wait."""
    looked, real = [], procs._stat
    monkeypatch.setattr(procs, "_stat", lambda pid: looked.append(int(pid)) or real(pid))
    process(box[0], 70, "waits", ["waits"], ppid=1, rss=9)
    for look in range(9):                                   # the first nine, to see that 70 does not run
        process(box[0], 71, "works", ["works"], ppid=1, rss=9, ticks=100 * look)
        row(box, 70)
    looked.clear()
    for look in range(9, 15):
        process(box[0], 71, "works", ["works"], ppid=1, rss=9, ticks=100 * look)
        assert row(box, 71)["cpu"] == 50.0                  # one second of processor time in each two
    assert looked.count(71) == 6 and looked.count(70) == 2


def test_a_program_that_woke_up_shows_its_share_of_the_time_since_it_was_last_read(box):
    process(box[0], 70, "waits", ["waits"], ppid=1, rss=9)
    for _ in range(5):
        row(box, 70)
    process(box[0], 70, "waits", ["waits"], ppid=1, rss=9, ticks=300)     # 3 s of processor time
    shares = [row(box, 70)["cpu"] for _ in range(4)]
    assert [share for share in shares if share] == [50.0]   # over the 6 s it was not read, never over the last 2 s


def test_after_a_lower_priority_the_next_look_reads_that_program_again(box):
    process(box[0], 70, "waits", ["waits"], ppid=1, rss=9)
    for _ in range(4):
        row(box, 70)
    process(box[0], 70, "waits", ["waits"], ppid=1, rss=9, nice=10)
    assert row(box, 70)["nice"] == 0                        # it rests: the last reading stands
    procs.reread(70)
    assert row(box, 70)["nice"] == 10


def test_a_lower_priority_asks_the_list_to_read_that_program_again(busy, monkeypatch):
    asked = []
    monkeypatch.setattr(procs, "reread", asked.append)
    asyncio.run(signals.nice(FakeCtx(), args_of(busy, nice=OWN + 2)))
    assert asked == [busy.pid]


def test_a_thread_of_the_kernel_offers_no_end(box):
    """No signal does anything to it, and the action says so: the page has to know it before."""
    process(box[0], 2, "kthreadd", [], "/", ppid=0, rss=0)
    process(box[0], 70, "nvidia-modeset/", [], "/", ppid=2, rss=0)
    process(box[0], 71, "bash", ["bash"], ppid=1, rss=9)
    why = ["refuse", "That is a part of the kernel. It cannot be ended."]
    assert row(box, 70)["protect"] == why and row(box, 2)["protect"] == why
    assert "protect" not in row(box, 71)
