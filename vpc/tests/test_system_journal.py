"""The topic `journal`: what it asks journalctl for, how it reads the answers, how a follow is batched and that its
program ends with the subscription. The follow runs a program of the test's own in place of journalctl."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

from vpc.agent.system import batch, journal
from vpc.common.protocol import VpcError
from vpc.tests.data.system.fakes import FakeCtx


def entry(message, cursor="s=1;i=1", t=1797998400_500000, prio="6", **fields):
    return json.dumps({"__CURSOR": cursor, "__REALTIME_TIMESTAMP": str(t), "PRIORITY": prio, "MESSAGE": message,
                       "_SYSTEMD_UNIT": "warp-svc.service"} | fields)


def test_a_line_of_bytes_is_decoded_and_its_colours_are_taken_off():
    text = "\x1b[2m2026\x1b[0m \x1b[32mINFO\x1b[0m héllo"
    row = journal.row(entry(list(text.encode())))
    assert row == {"t": 1797998400.5, "prio": 6, "unit": "warp-svc.service", "msg": "2026 INFO héllo"}
    assert journal.row(entry("a\x07b\ttab\x1b]0;title\x07"))["msg"] == "ab\ttab"
    assert journal.row(entry(None))["msg"] == ""
    assert journal.row(entry("x" * 9000))["msg"] == "x" * journal.LONGEST
    assert journal.row("not json") is None
    assert journal.row(entry("k", _SYSTEMD_UNIT=None, SYSLOG_IDENTIFIER="kernel"))["unit"] == "kernel"
    assert journal.row(entry("u", _SYSTEMD_USER_UNIT="pipewire.service"))["unit"] == "pipewire.service"


def test_a_line_with_odd_fields_does_not_end_the_view():
    """Any program may write any field to the journal, also twice."""
    for prio in ("²", "99", "-1", "", ["3", "4"]):
        assert journal.row(entry("x", prio=prio))["prio"] == 6, prio
    assert journal.row(entry(["one", "two"]))["msg"] == "one\ntwo"
    assert journal.row(entry([300, "two"]))["msg"] == "two"


def test_the_command_that_sudo_or_cron_wrote_down_is_masked():
    row = journal.row(entry("mercy : TTY=pts/1 ; USER=root ; COMMAND=/usr/bin/mysql --password hunter2 db"))
    assert "hunter2" not in row["msg"] and row["msg"].startswith("mercy : TTY=pts/1 ; USER=root ; COMMAND=")
    assert "hunter2" not in journal.row(entry("(root) CMD (curl -u me:hunter2 https://x)"))["msg"]
    assert journal.row(entry("the password is shown to nobody"))["msg"] == "the password is shown to nobody"


def run(ctx, args):
    got = []

    async def emit(data):
        got.append(data)
    asyncio.run(journal.run(ctx, args, emit))
    return got


def test_a_page_asks_for_the_older_lines_and_gives_them_oldest_first():
    ctx = FakeCtx(runs=[(["journalctl"], entry("new", "s=9;i=9") + "\n" + entry("old", "s=1;i=1") + "\n")])
    [page] = run(ctx, {"follow": False, "before": "s=10;i=10;b=a", "priority": "warning", "boot": -1,
                       "unit": "ssh.service", "q": "a(b.c"})
    assert [r["msg"] for r in page["rows"]] == ["old", "new"]
    assert page["cursor"] == "s=1;i=1" and page["skipped"] == 0
    argv = ctx.ran[0]
    assert argv[:2] == ["journalctl", "-q"] and "--reverse" in argv and "--after-cursor=s=10;i=10;b=a" in argv
    assert argv[argv.index("-u") + 1] == "ssh.service" and argv[argv.index("-p") + 1] == "warning"
    assert argv[argv.index("-b") + 1] == "-1" and "--grep=a\\(b\\.c" in argv and "--case-sensitive=false" in argv


def test_a_user_unit_is_asked_of_the_users_journal():
    ctx = FakeCtx(runs=[(["journalctl"], "")])
    [page] = run(ctx, {"follow": False, "user_unit": "pipewire.service"})
    assert page == {"rows": [], "skipped": 0, "cursor": None}
    assert ctx.ran[0][ctx.ran[0].index("--user-unit") + 1] == "pipewire.service"


@pytest.mark.parametrize("args", [
    {"unit": "*.service"}, {"unit": "--output=export"}, {"unit": "a.service", "user_unit": "b.service"},
    {"before": "s=1 --file=/etc/shadow"}, {"priority": "7"}, {"boot": 1}, {"q": "x" * 201}, {"follow": "yes"}])
def test_a_journal_question_that_is_no_question_is_refused(args):
    with pytest.raises(VpcError) as error:
        run(FakeCtx(runs=[(["journalctl"], "")]), args)
    assert error.value.code == "bad_args"


def test_a_journalctl_that_fails_says_why():
    with pytest.raises(VpcError) as error:
        run(FakeCtx(runs=[(["journalctl"], 1, "", "Data from the specified boot is not available\n")]),
            {"follow": False, "boot": -1})
    assert error.value.code == "failed" and "not available" in error.value.msg


def fake_journalctl(folder: Path, lines: int, then: str) -> list[str]:
    script = folder / "journalctl.py"
    script.write_text(
        "import json, os, sys, time\n"
        f"open({str(folder / 'pid')!r}, 'w').write(str(os.getpid()))\n"
        f"for i in range({lines}):\n"
        "    print(json.dumps({'__CURSOR': f's={i}', '__REALTIME_TIMESTAMP': '1', 'MESSAGE': f'line {i}'}))\n"
        f"sys.stdout.flush()\n{then}\n")
    return [sys.executable, str(script)]


def alive(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as file:
            return file.read().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False


def test_five_hundred_lines_become_two_hundred_and_three_hundred_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "JOURNALCTL", fake_journalctl(tmp_path, 500, "time.sleep(0.01)"))
    got = run(FakeCtx(), {"follow": True})
    assert sum(len(b["rows"]) + b["skipped"] for b in got) == 500
    assert max(len(b["rows"]) for b in got) <= 200
    if len(got) == 1:
        assert len(got[0]["rows"]) == 200 and got[0]["skipped"] == 300 and got[0]["rows"][0]["msg"] == "line 300"


def test_the_program_of_a_follow_ends_with_its_subscription(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "JOURNALCTL", fake_journalctl(tmp_path, 3, "time.sleep(60)"))

    async def watch():
        first = asyncio.Event()
        got = []

        async def emit(data):
            got.append(data)
            first.set()
        task = asyncio.ensure_future(journal.run(FakeCtx(), {"follow": True}, emit))
        await asyncio.wait_for(first.wait(), 10)
        pid = int((tmp_path / "pid").read_text())
        assert alive(pid)
        task.cancel()                                   # what the core does at `unsub` and when the browser goes
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not alive(pid)
        return got
    [batch_] = asyncio.run(watch())
    assert [r["msg"] for r in batch_["rows"]] == ["line 0", "line 1", "line 2"] and batch_["cursor"] == "s=0"


def test_a_quiet_follow_answers_at_once_that_nothing_is_there(tmp_path, monkeypatch):
    monkeypatch.setattr(journal, "JOURNALCTL", fake_journalctl(tmp_path, 0, "pass"))
    assert run(FakeCtx(), {"follow": True}) == [{"rows": [], "skipped": 0, "cursor": None}]


def test_what_is_sent_waits_half_a_second_and_the_rest_is_counted():
    sent = []

    async def produce(push):
        for i in range(10):
            push(i)

    async def emit(rows, skipped):
        sent.append((rows, skipped))
    asyncio.run(batch.pump(produce, lambda i: i, emit, cap=4, every=0.01))
    assert sent == [([6, 7, 8, 9], 6)]
