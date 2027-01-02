"""What broke when the root core was attacked on purpose: folders that are gone, a start in the middle of things, a side
that does not read, a loop that ends while a thread still waits for it."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
import threading
import time

import pytest

from vpc.common import mask
from vpc.root import cli, jobrun, jobs, store, tickets, undo
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import UNDO, Wire, commands


@scenario
async def test_lock_everything_and_off_work_also_when_the_log_is_gone(lab):
    async with lab() as it:
        phone = await it.ready()
        for cmd, holds in (
            ("lock_all", lambda: it.core.sessions.until(phone.device) is None),
            ("close_door", lambda: not it.core.store.state["door"]),
            ("off", lambda: it.core.store.state["off"]),
        ):
            shutil.rmtree(it.core.config.log_dir)
            assert await it.admin(cmd, root=False) is True and holds(), cmd
            assert it.audit(), cmd  # and the log goes on in a new folder
        assert it.core.audit.verify()["ok"]


@scenario
async def test_what_takes_access_away_does_not_wait_for_the_log(lab, monkeypatch):
    async with lab() as it:

        def broken(*_):
            raise RuntimeError("the log")

        monkeypatch.setattr(it.core.audit, "write", broken)
        with pytest.raises(RuntimeError):
            await it.admin("off", root=False)
        assert it.core.store.state["off"]


# jobs


@scenario
async def test_jobs_that_had_ended_are_not_running_again_after_a_start(lab):
    """The phone would be told of each end a second time, and nothing new could begin."""
    async with lab(answers=[{"argv": ["apt-get"], "rc": 1, "out": "no room\n"}]) as it:
        for _ in range(jobs.AT_ONCE + 1):
            await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])
            await it.settle(lambda: all(job["state"] == "failed" for job in it.core.jobs.all()))
        await it.again()
        assert {(job["state"], job["line"]) for job in it.core.jobs.all()} == {("failed", "no room")}
        await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])
        await asyncio.sleep(0.7)
        assert len({event["id"] for event in it.events if event["event"] == "job"}) == 1  # only the new one
        it.pass_time(jobs.KEPT_FOR - 60)
        await it.again()
        it.pass_time(120)
        it.core.jobs.sweep()
        assert it.core.jobs.all() == []  # an hour after their end, not after the last start


@scenario
async def test_a_cancelled_job_that_was_killed_stays_cancelled(lab):
    async with lab() as it:
        folder = it.core.jobs.folder
        note = {"title": "t", "kind": "k", "argv": [], "env": {}, "parse": "", "started": 1, "cancelled": True}
        (folder / "j000000000001.json").write_text(json.dumps(note))
        await it.again()
        await it.settle(lambda: it.core.jobs.all()[0]["state"] != "running", 15)
        assert it.core.jobs.all()[0]["state"] == "cancelled"


@scenario
async def test_only_the_line_that_is_shown_is_masked(lab, monkeypatch):
    """Masking 32 MB of output line by line stood still for half a minute, and with it every lock."""
    masked, real = [], mask.command
    monkeypatch.setattr(mask, "command", lambda line: masked.append(line) or real(line))
    out = "Get:1 http://archive\n" * 5000 + "password=GEHEIM " + "x" * 100_000
    async with lab(answers=[{"argv": ["apt-get"], "out": out}]) as it:
        await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])
        await it.settle(lambda: it.core.jobs.all()[0]["state"] == "done")
        assert it.core.jobs.all()[0]["line"].startswith("password=*** xxx")
        assert len([line for line in masked if isinstance(line, str)]) <= 2 and max(map(len, masked)) < 10_000


def test_a_job_ends_with_its_command_not_with_what_that_left_behind(tmp_path):
    """A program that a package starts in the background keeps the output open: the job then ran for ever."""
    name, begun = "j000000000001", time.monotonic()
    command = f"echo one; sleep 30 & echo $! >{tmp_path}/pid; echo two; exit 3"
    (tmp_path / f"{name}.json").write_text(json.dumps({"argv": ["sh", "-c", command], "env": {}}))
    try:
        assert jobrun.main(tmp_path, name) == 0 and time.monotonic() - begun < 10
        assert (tmp_path / f"{name}.rc").read_text() == "3" and (tmp_path / f"{name}.out").read_text() == "one\ntwo\n"
    finally:
        os.kill(int((tmp_path / "pid").read_text()), 9)


@scenario
async def test_a_command_that_the_system_does_not_start_is_an_error_like_every_other(lab):
    async with lab(record=False) as it:
        await refused(it.core.run(["true", "x" * 200_000]), "failed")  # longer than an argument may be


# connections


@scenario
async def test_an_agent_hears_of_all_jobs_also_when_they_hold_very_much(lab):
    """More than may lie unsent: it was cut at every try, and with it every browser."""
    async with lab() as it, Wire(it) as wire:
        it.core.emit = it.server.emit
        for number in range(jobs.KEPT):
            job = jobs.Job(f"j{number:012x}", {"title": "t", "kind": "k", "started": 0}, parse=len)
            job.state, job.ended, job.rows = "done", it.core.clock.now(), [{"path": "x" * 3000}] * 1000
            it.core.jobs._all[job.id] = job
        await wire.ask("events")
        assert [(await wire.line())["id"] for _ in range(jobs.KEPT)] == list(it.core.jobs._all)
        assert (await wire.ask("hello"))["ok"]


def test_a_download_that_nobody_reads_does_not_keep_the_service_from_ending():
    """The thread waited for a loop that had ended, and the program for the thread, until systemd killed it."""
    ended, loop = threading.Event(), asyncio.new_event_loop()

    class Stalled:
        def write(self, data):
            pass

        async def drain(self):
            await asyncio.Event().wait()

    def work(write):
        try:
            write(b"x")
        finally:
            ended.set()

    async def begin():
        begin.task = asyncio.ensure_future(tickets.send_pieces(Stalled(), work))
        await asyncio.sleep(0.1)

    loop.run_until_complete(begin())
    begin.task.cancel()
    loop.run_until_complete(asyncio.sleep(0))
    loop.close()
    assert ended.wait(5)


# the way back at a start


@scenario
async def test_what_does_not_go_back_at_the_start_is_tried_once_more_at_the_next(lab, monkeypatch):
    monkeypatch.setattr(undo, "PAUSE", 0)
    async with lab() as it:
        path = _armed(it, "abc")
        it.answer([{"argv": UNDO["run"][0], "rc": 8, "err": "NetworkManager is not running."}])
        await it.again()
        assert store.read(path)["state"] == "failed"
        it.answer([])
        before = commands(it).count(UNDO["run"][0])
        await it.again()
        assert commands(it).count(UNDO["run"][0]) == before + 1 and not path.exists()


@scenario
async def test_a_note_that_makes_no_sense_stops_no_other(lab, monkeypatch):
    async with lab() as it:
        for name in ("aaa", "ccc"):
            store.write(undo.pending(it.core.config.state_dir, name), b'{"state": "armed"}')
        path = _armed(it, "bbb")
        await it.again()
        assert UNDO["run"][0] in commands(it) and not path.exists()
        await it.settle(lambda: len(it.audit("change_reverted")) == 3)
        assert sum("could not be put back" in text for text in it.telegram.texts()) <= 2
        assert not list(it.core.config.state_dir.glob("pending-*.json"))


def _armed(it, name: str):
    path = undo.pending(it.core.config.state_dir, name)
    store.write(path, json.dumps({"id": name, "kind": "rev", "what": "Wi-Fi off", "state": "armed", "boot": "x",
                                  "checkpoint": "", "undo": UNDO, "msg": ""}).encode())
    return path


# the chat and the command


@scenario
async def test_a_question_that_he_deleted_is_asked_anew(lab):
    async with lab() as it:
        question = {"req": "r1", "browser": "Chrome on Windows", "origin": "https://x", "same": None, "others": 0}
        it.core.notices.asked(question)
        await it.settle(lambda: len(it.telegram.calls) == 1)
        it.telegram.fail = [400]  # what Telegram says to an edit of a message that is gone
        it.core.notices.asked({**question, "req": "r2"})
        await it.settle(lambda: len(it.telegram.calls) == 2)
        method, body = it.telegram.calls[1]
        assert method == "sendMessage" and "message_id" not in body
        assert body["reply_markup"]["inline_keyboard"][0][1]["callback_data"].endswith(":r2")
        it.core.notices.asked({**question, "req": "r3"})
        await it.settle(lambda: len(it.telegram.calls) == 3)
        assert it.telegram.calls[2][0] == "editMessageText" and it.telegram.calls[2][1]["message_id"] == 2


@scenario
async def test_a_list_that_nobody_reads_to_its_end_is_no_error(lab):
    """`sudo vpc log | head -1`"""
    async with lab() as it:
        for _ in range(300):
            it.core.audit.write("use", {"act": "files.mkdir", "args": {"path": "/x" * 90}})
        for args in (["log"], ["status"]):
            ours, theirs = os.pipe()
            os.close(ours)
            child = await asyncio.create_subprocess_exec(
                sys.executable, "-I", cli.__file__, *args, stdout=theirs, stderr=subprocess.PIPE,
                env={"VPC_TEST": "1", "VPC_ROOT_CONFIG": str(it.folder / "root.json"),
                     "XDG_RUNTIME_DIR": str(it.folder), "PATH": "/usr/bin"},
            )
            os.close(theirs)
            assert (await asyncio.wait_for(child.communicate(), 20))[1] == b"" and child.returncode == 0


def test_a_changed_log_is_named_by_the_number_that_the_list_shows(monkeypatch, capsys):
    monkeypatch.setattr(cli, "admin", lambda *_, **__: {"ok": False, "lines": 12, "cut": 0, "broken": 5021})
    assert cli.main(["log", "--verify"]) == 1
    said = capsys.readouterr().err
    assert "entry 5021" in said and "of 12" not in said
