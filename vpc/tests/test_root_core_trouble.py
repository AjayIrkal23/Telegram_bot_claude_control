"""The bad cases of the root core: two at once, a full disk, a chat or a phone that does not answer, a command that
cannot start, a cancel that does not cancel."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor

from vpc.common.files.jobs import parse
from vpc.root import jobrun, jobs, tickets, undo
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401
from vpc.tests.fixtures.rootparts import Wire, states  # noqa: F401

PLANNED = {"run": [["shutdown", "-c"]]}


def worker(tmp_path, monkeypatch, seconds: float) -> list[str]:
    """Our own worker in its place, which really runs in test mode: argv of a job that takes so long."""
    slow = tmp_path / "worker.py"
    slow.write_text(f"import os, time\nprint(os.getpid(), flush=True)\ntime.sleep({seconds})\n")
    monkeypatch.setattr(jobs, "WORKER", slow)
    return ["/usr/bin/python3", str(slow)]


def ended(it) -> bool:
    return all(job["state"] != "running" for job in it.core.jobs.all())


@scenario
async def test_jobs_started_at_once_keep_to_the_limit(lab, tmp_path, monkeypatch):
    argv = worker(tmp_path, monkeypatch, 1)
    async with lab() as it:
        rctx = it.core.context(None, "rfiles.search")
        made = await asyncio.gather(*(rctx.job("Search", argv) for _ in range(12)), return_exceptions=True)
        assert [getattr(one, "code", None) for one in made].count("busy") == 12 - jobs.AT_ONCE
        await it.settle(lambda: ended(it), 20)


@scenario
async def test_a_job_with_long_names_still_fits_into_one_line(lab):
    """A letter outside ASCII takes six bytes on the socket: the rows are counted as they travel."""
    row = "row " + json.dumps({"name": "ä" * 3000}, ensure_ascii=False)
    async with lab(answers=[{"argv": ["apt-get"], "out": "\n".join([row] * 500)}]) as it, Wire(it) as wire:
        it.core.emit = it.server.emit
        await wire.ask("events")
        await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get"], parse=parse)
        events = [await wire.line()]
        while events[-1].get("state") == "running":
            events.append(await wire.line())
        assert [event.get("event") for event in events] == ["job"] * len(events)
        assert events[-1]["state"] == "done" and events[-1]["line"] == f"More than {len(events[-1]['rows'])}"


@scenario
async def test_a_cancelled_job_ends_also_on_a_full_disk(lab, tmp_path, monkeypatch):
    argv = worker(tmp_path, monkeypatch, 8)
    async with lab() as it:
        made = await it.core.context(None, "rfiles.du").job("Sizes", argv)
        await it.settle(lambda: it.core.jobs.all()[0]["line"].isdigit())
        pid = it.core.jobs.all()[0]["line"]

        def full(self, job):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(jobs.Jobs, "_write_note", full)
        await it.core.jobs.cancel(made["id"])
        await it.settle(lambda: b"worker.py" not in _command(pid), 3)


def _command(pid: str) -> bytes:
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as file:
            return file.read()
    except OSError:
        return b""


@scenario
async def test_the_twenty_that_ended_last_are_kept(lab):
    async with lab() as it:
        for number in range(25):                        # the one that began first ended last
            job = jobs.Job(f"j{number:012x}", {"title": "t", "kind": "k", "started": 0})
            job.state, job.ended = "done", it.core.clock.now() - number
            it.core.jobs._all[job.id] = job
        it.core.jobs.sweep()
        assert [job["id"] for job in it.core.jobs.all()] == [f"j{number:012x}" for number in range(20)]


def test_a_job_on_a_full_disk_still_says_how_it_ended(tmp_path, monkeypatch):
    class Full:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def write(self, data):
            raise OSError(28, "No space left on device")

    name = "j000000000001"
    (tmp_path / f"{name}.json").write_text(json.dumps({"argv": ["echo", "x"], "env": {}}))
    monkeypatch.setattr(jobrun, "open", lambda *_: Full(), raising=False)
    assert jobrun.main(tmp_path, name) == 0 and (tmp_path / f"{name}.rc").read_text() == "127"


@scenario
async def test_a_cancel_that_fails_says_so_and_the_restart_stays_planned(lab):
    async with lab() as it:
        rctx = it.core.context()
        await rctx.guard("count", "Restart", 900, undo=PLANNED)
        it.answer([{"argv": ["shutdown", "-c"], "rc": 1, "err": "Access denied"}])
        assert (await refused(rctx.cancel_count(), "failed")).msg == "Access denied"
        assert states(it) == ["pending"] and len(it.core.changes.all()) == 1
        it.answer([])
        assert await rctx.cancel_count() is True and states(it)[-1] == "cancelled"


@scenario
async def test_a_restart_cannot_be_cancelled_before_it_is_planned(lab):
    """Cancelled between: `shutdown -c` would run before `shutdown -r`, and the restart would come all the same."""
    async with lab() as it:
        rctx, gate = it.core.context(), asyncio.Event()

        async def prepare():
            await gate.wait()

        planning = asyncio.ensure_future(rctx.guard("count", "Restart", 900, prepare=prepare, undo=PLANNED))
        await asyncio.sleep(0.05)
        await refused(rctx.cancel_count(), "busy")
        gate.set()
        assert (await planning)["state"] == "pending" and await rctx.cancel_count() is True


class Phones:
    def __init__(self):
        self.told = []

    async def tell(self, kind, text, view="", tag="", silent=False):
        self.told.append(text)
        return False

    def lapse(self):
        pass


@scenario
async def test_a_chat_that_does_not_answer_holds_no_phone_up(lab):
    async with lab() as it:
        it.core.push = phones = Phones()
        it.core.notices.api.waits = (60,)
        it.core.notices.api.config.bot_api = "http://127.0.0.1:1"   # nobody is there
        it.core.notices.lockout("one")
        it.core.notices.lockout("two")
        await it.settle(lambda: phones.told == ["one", "two"], 3)


@scenario
async def test_one_message_that_breaks_does_not_end_all_that_follow(lab):
    async with lab() as it:
        real = it.core.notices.api.post

        async def once(*_):
            it.core.notices.api.post = real
            raise RuntimeError("broken")

        it.core.notices.api.post = once
        it.core.notices.say("one")
        it.core.notices.say("two")
        await it.settle(lambda: it.telegram.texts() == ["<b>mercy</b>\ntwo"], 3)


@scenario
async def test_without_a_token_the_journal_says_that_nothing_is_sent(lab, capfd):
    it = lab()
    (it.folder / "bot.env").write_text("")
    async with it:
        assert "nothing is sent to the chat" in capfd.readouterr().err


@scenario
async def test_a_download_that_nobody_reads_holds_up_no_command():
    loop, read = asyncio.get_running_loop(), asyncio.Event()
    loop.set_default_executor(ThreadPoolExecutor(1))    # as when every thread for commands is taken

    class Stalled:
        def write(self, data):
            pass

        async def drain(self):
            await read.wait()

    sending = asyncio.ensure_future(tickets.send_pieces(Stalled(), lambda write: write(b"x")))
    try:
        await asyncio.sleep(0.1)
        assert await asyncio.wait_for(loop.run_in_executor(None, int, "7"), 2) == 7
    finally:
        read.set()
        await sending


def test_a_way_back_whose_command_cannot_start_says_so_and_goes_on(tmp_path, monkeypatch):
    monkeypatch.setattr(undo, "PAUSE", 0)
    ran = []

    def run(argv, timeout=0):
        if argv == ["first"]:
            raise OSError(12, "Cannot allocate memory")
        ran.append(argv)
        return 0, "", ""

    path = undo.pending(tmp_path, "abc123")
    path.write_text(json.dumps({"id": "abc123", "what": "x", "state": "armed", "boot": "another", "checkpoint": "",
                                "msg": "", "undo": {"run": [["first"], ["second"]]}}))
    path.chmod(0o600)
    found = undo.perform(path, run)
    assert (found["state"], found["msg"], ran) == ("failed", "Cannot allocate memory", [["second"]])
