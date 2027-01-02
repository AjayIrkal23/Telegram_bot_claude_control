"""The processes: the topic `procs` from a tree like /proc, and `proc.signal`, `proc.nice`, `proc.ionice` on a child of
the test's own. Nothing that was not started here is ever signalled."""
import asyncio
import os
import subprocess

import pytest

from vpc.agent.system import procs, signals, sysfs
from vpc.common import protect
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx, process

ME = os.getuid()
TICKS = os.sysconf("SC_CLK_TCK")


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A tree with a few programs; the clock of the samples stands still until a test moves it."""
    monkeypatch.setattr(sysfs, "PROC", str(tmp_path))
    now = [100.0]
    monkeypatch.setattr(procs, "SAMPLER", procs.sampler(lambda: now[0], lambda s: now.__setitem__(0, now[0] + s)))
    procs.forget()
    monkeypatch.setattr(protect, "docker_names", lambda: {})
    process(tmp_path, 1, "systemd", ["/sbin/init"], "/init.scope", ppid=0, rss=100)
    process(tmp_path, 50, "firefox", ["/usr/bin/firefox", "--password", "hunter2"], ppid=1, ticks=0, rss=900)
    process(tmp_path, 60, "python3", ["python3", "-m", "http.server"], ppid=50, ticks=0, rss=300)
    process(tmp_path, 70, "kworker/0:1", [], "/", ppid=2)
    process(tmp_path, 80, "DOCKET-Flask_Ap", ["DOCKET-Flask_Application-5001"], ppid=1, rss=5,
            cgroup="/user.slice/user-1000.slice/user@1000.service/app.slice/vte-spawn-1.scope")
    return tmp_path, now


def spin(box, pid, comm, cpu_seconds, **more):
    """Writes the stat of `pid` anew with this much processor time."""
    process(box[0], pid, comm, more.pop("argv", [comm]), ticks=int(cpu_seconds * TICKS), **more)


def read(ctx=None, **args):
    return asyncio.run(procs.read(ctx or FakeCtx(), args))


def test_rows_say_name_user_cpu_memory_and_unit_and_the_busiest_is_first(box):
    def sleep(seconds):
        box[1][0] += seconds
        spin(box, 60, "python3", 0.5, ppid=50, rss=300)
    procs.SAMPLER.sleep = sleep
    data = read()
    assert data["total"] == 5
    first = data["rows"][0]
    assert first["pid"] == 60 and first["cpu"] == 50.0 and first["name"] == "python3"
    assert first["ppid"] == 50 and first["start"] == 100 and first["rss"] == 300 * os.sysconf("SC_PAGE_SIZE")
    assert first["own"] is True and first["nice"] == 0 and first["user"]
    names = {row["pid"]: row["name"] for row in data["rows"]}
    assert names[80] == "DOCKET-Flask_Application-5001"          # never the name the kernel cut
    assert names[70] == "kworker/0:1"


def test_the_command_line_is_masked_and_only_there_when_unlocked(box):
    rows = {row["pid"]: row for row in read(sort="mem")["rows"]}
    assert rows[50]["cmd"] == "/usr/bin/firefox --password ***"
    assert "hunter2" not in str(rows)
    locked = {row["pid"]: row for row in read(FakeCtx(unlocked=False), sort="mem")["rows"]}
    assert "cmd" not in locked[50]


def test_sorts_searches_and_keeps_sixty(box):
    assert [r["pid"] for r in read(sort="mem")["rows"]][:3] == [50, 60, 1]
    assert [r["name"] for r in read(sort="name")["rows"]][0] == "DOCKET-Flask_Application-5001"
    assert [r["pid"] for r in read(q="http.server")["rows"]] == [60]
    assert [r["pid"] for r in read(q="FIRE")["rows"]] == [50]
    assert read(FakeCtx(unlocked=False), q="http.server")["rows"] == []        # a locked PC does not search commands
    assert [r["pid"] for r in read(q="70")["rows"]] == [70]
    for pid in range(100, 200):
        process(box[0], pid, "sleep", ["sleep"], ppid=1, rss=1)
    box[1][0] += 2                                                # within 0.8 s the same sample is given again
    data = read(sort="mem")
    assert data["total"] == 105 and len(data["rows"]) == procs.TOP
    assert len(read(q="sleep")["rows"]) == 100                    # what matches is all there
    assert read(sort="name", q="1")["rows"][0]["pid"] == 1        # the searched number comes first, never cut: its sheet asks by it


def test_a_tree_keeps_the_parents_of_every_row(box):
    data = read(q="http.server", tree=True)
    assert {r["pid"] for r in data["rows"]} == {1, 50, 60}


def test_the_first_few_come_without_commands_and_without_a_look_for_verdicts(box, monkeypatch):
    def never(*a):
        raise AssertionError("no verdict is asked for the overview")
    monkeypatch.setattr(protect, "check_pids", never)
    data = read(sort="mem", top=2)
    assert data["total"] == 5 and [r["pid"] for r in data["rows"]] == [50, 60]
    assert all("cmd" not in r and "protect" not in r for r in data["rows"])


@pytest.mark.parametrize("args", [{"sort": "disk"}, {"q": 5}, {"q": "x" * 101}, {"tree": "yes"}, {"top": 61}])
def test_bad_arguments_are_refused(box, args):
    with pytest.raises(VpcError) as error:
        read(**args)
    assert error.value.code == "bad_args"


def test_the_overview_reads_every_program_half_as_often(box, monkeypatch):
    taken = []
    real = procs.SAMPLER.take
    monkeypatch.setattr(procs.SAMPLER, "take", lambda: taken.append(1) or real())
    for _ in range(5):                                      # five looks, two seconds apart
        read(top=2)
        box[1][0] += 2
    assert len(taken) == 4                                  # two at the first, then every other look
    taken.clear()
    read()
    assert len(taken) == 1


def test_a_look_for_verdicts_is_rare_and_a_search_asks_at_once(box, monkeypatch):
    asked = []
    monkeypatch.setattr(protect, "check_pids", lambda pids, *a: asked.append(set(pids)) or {})
    read(sort="mem")
    process(box[0], 95, "new", ["new"], ppid=1, rss=999)
    box[1][0] += 2
    read(sort="mem")                                        # the new one waits for the next look
    assert len(asked) == 1
    box[1][0] += 2
    read(q="new")                                           # searched for: at once
    assert asked[-1] == {95} and len(asked) == 2


def test_protected_programs_carry_their_level_and_their_reason(box):
    rows = {row["pid"]: row for row in read(FakeCtx("girni"), sort="mem")["rows"]}
    assert rows[1]["protect"][0] == "refuse"
    assert rows[80]["protect"] == ["danger", "The licence app and the data uploader in terminal windows stop, and "
                                             "nothing starts them again."]
    assert "protect" not in rows[60]
    assert "protect" not in {row["pid"]: row for row in read(FakeCtx("mercy"), sort="mem")["rows"]}[80]


def test_a_program_of_a_service_that_restarts_says_which(box):
    process(box[0], 90, "nginx", ["nginx"], "/system.slice/nginx.service", uid=None, ppid=1, rss=999)
    process(box[0], 91, "claude", ["claude"], "/system.slice/claude-rc-bot.service", uid=None, ppid=1, rss=998)
    units = "Id=nginx.service\nRestart=always\n\nId=claude-rc-bot.service\nRestart=always\n"
    ctx = FakeCtx(runs=[(["systemctl", "show", "-p", "Id,Restart", "--"], units)])
    rows = {row["pid"]: row for row in asyncio.run(procs.read(ctx, {"sort": "mem"}))["rows"]}
    assert rows[90]["unit"] == "nginx.service" and rows[90]["service"] == {"unit": "nginx.service", "user": False}
    assert "service" not in rows[50] and "service" not in rows[91]      # nobody may stop the bot's service
    asyncio.run(procs.read(ctx, {"sort": "mem"}))
    assert len(ctx.commands("systemctl", "show")) == 1            # asked once, not at every look


def test_a_program_in_a_container_names_it(box, monkeypatch):
    ident = "ab" * 32
    monkeypatch.setattr(protect, "docker_names", lambda: {ident: ("cvat_server", "cvat")})
    process(box[0], 91, "python", ["python"], f"/system.slice/docker-{ident}.scope", ppid=1, rss=999)
    rows = {row["pid"]: row for row in read(FakeCtx("girni"), sort="mem")["rows"]}
    assert rows[91]["container"] == {"id": ident, "name": "cvat_server"} and rows[91]["protect"][0] == "danger"


# the actions, on a real child

@pytest.fixture
def child():
    program = subprocess.Popen(["/usr/bin/sleep", "60"])
    yield program
    program.kill()
    program.wait()


def args_of(program, **more):
    with open(f"/proc/{program.pid}/stat", "rb") as file:
        start = int(file.read().rsplit(b")", 1)[1].split()[19])
    return {"pid": program.pid, "start": start} | more


def test_a_program_with_another_start_time_is_not_signalled(child):
    args = args_of(child, sig="kill")
    args["start"] += 1
    with pytest.raises(VpcError) as error:
        asyncio.run(signals.signal_(FakeCtx(), args))
    assert error.value.code == "not_found"
    assert child.poll() is None


def test_proc_signal_ends_its_own_program(child):
    assert asyncio.run(signals.signal_(FakeCtx(), args_of(child, sig="term"))) is None
    assert child.wait(5) == -15


def test_proc_signal_refuses_a_program_of_another_user_and_one_that_is_gone(child, monkeypatch):
    with monkeypatch.context() as other:
        other.setattr(signals.os, "getuid", lambda: 4242)           # the child is now somebody else's
        with pytest.raises(VpcError) as error:
            asyncio.run(signals.signal_(FakeCtx(), args_of(child, sig="kill")))
        assert error.value.code == "refused" and child.poll() is None
    with pytest.raises(VpcError) as error:
        asyncio.run(signals.signal_(FakeCtx(), {"pid": 1, "start": signals.started(1), "sig": "term"}))
    assert error.value.code == "refused"
    with pytest.raises(VpcError) as error:
        asyncio.run(signals.signal_(FakeCtx(), {"pid": 2**31 - 2, "start": 1, "sig": "term"}))
    assert error.value.code == "not_found"
    for pid in (0, -1):
        with pytest.raises(VpcError):
            asyncio.run(signals.signal_(FakeCtx(), {"pid": pid, "start": 1, "sig": "kill"}))


@pytest.mark.parametrize("level, code", [("danger", "need_danger"), ("refuse", "refused")])
def test_what_is_protected_is_not_signalled(child, monkeypatch, level, code):
    monkeypatch.setattr(protect, "check_pid", lambda pid, pc: (level, "Because."))
    args = args_of(child, sig="term")
    with pytest.raises(VpcError) as error:
        asyncio.run(signals.signal_(FakeCtx(), args))
    assert error.value.code == code and child.poll() is None
    if level == "danger":
        assert error.value.extra == {"why": "Because.", "act": "proc.protected", "args": args}


def test_proc_nice_lowers_a_priority_and_cannot_raise_it_back(child):
    asyncio.run(signals.nice(FakeCtx(), args_of(child, nice=10)))
    assert os.getpriority(os.PRIO_PROCESS, child.pid) == 10
    with pytest.raises(VpcError) as error:
        asyncio.run(signals.nice(FakeCtx(), args_of(child, nice=0)))
    assert error.value.code == "refused" and "lower" in error.value.msg


def test_proc_nice_on_a_program_that_ends_just_then_says_that_it_ended(child, monkeypatch):
    def gone(*args):
        raise ProcessLookupError
    monkeypatch.setattr(signals.os, "setpriority", gone)
    with pytest.raises(VpcError) as error:
        asyncio.run(signals.nice(FakeCtx(), args_of(child, nice=10)))
    assert error.value.code == "not_found" and "ended" in error.value.msg


def test_a_silent_systemd_costs_the_mark_of_a_service_not_the_list(box):
    process(box[0], 90, "nginx", ["nginx"], "/system.slice/nginx.service", uid=None, ppid=1, rss=999)

    class Silent(FakeCtx):
        async def run(self, argv, stdin=None, timeout=20, env=None):
            raise VpcError("timeout", "systemctl did not answer within 10 s.")
    rows = {row["pid"]: row for row in asyncio.run(procs.read(Silent(), {"sort": "mem"}))["rows"]}
    assert 50 in rows and "service" not in rows[90]


@pytest.mark.parametrize("given, words",[("idle", ["-c", "3"]), ("best", ["-c", "2", "-n", "4"])])
def test_proc_ionice_asks_the_program_for_the_disk_class(child, given, words):
    ctx = FakeCtx(runs=[(["ionice"], "")])
    asyncio.run(signals.ionice(ctx, args_of(child, **{"class": given})))
    assert ctx.ran == [["ionice", *words, "-p", str(child.pid)]]
