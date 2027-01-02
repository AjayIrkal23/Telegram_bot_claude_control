"""Long commands of root and the commands themselves: rows, progress, cancelling, and a restart in between."""

import asyncio
import json
import os
import time
import types
from pathlib import Path

import pytest

from vpc.common import files
from vpc.common.files.jobs import parse
from vpc.common.protocol import VpcError
from vpc.root import jobrun, jobs, runner
from vpc.tests.fixtures.rootlab import browser, lab, refused, scenario, telegram  # noqa: F401


def install(it, act: str, start):
    async def verb(rctx, args, secret):
        return {"job": (await start(rctx, args))["id"]}

    it.core.areas.verbs[act] = verb


def job(it, job_id: str) -> dict:
    return next(j for j in it.core.jobs.all() if j["id"] == job_id)


def search(folder):
    argv, parse = files.search_command(str(folder), "needle", False)
    return lambda rctx, args: rctx.job("Search", argv, parse=parse)


@scenario
async def test_a_file_job_really_runs_and_its_rows_arrive(lab, tmp_path):
    for number in range(3):
        (tmp_path / f"needle{number}").write_text("x")
    async with lab() as it:
        phone = await it.ready()
        install(it, "rfiles.search", search(tmp_path))
        answer = await phone.act("rfiles.search", {"root": str(tmp_path), "q": "needle", "content": False})
        await it.settle(lambda: job(it, answer["result"]["job"])["state"] != "running")
        done = job(it, answer["result"]["job"])
        assert set(done) == {"id", "title", "kind", "state", "progress", "line", "started", "root", "rows"}
        assert (done["kind"], done["state"], done["root"], done["title"]) == ("rfiles.search", "done", True, "Search")
        assert sorted(row["path"] for row in done["rows"]) == [str(tmp_path / f"needle{n}") for n in range(3)]
        sent = [e for e in it.events if e["event"] == "job"]
        assert sent[0]["state"] == "running" and sent[-1] == {"event": "job", **done}


@scenario
async def test_a_command_is_recorded_and_its_last_line_says_why_it_failed(lab):
    async with lab(
        answers=[{"argv": ["apt-get"], "rc": 100, "out": "Reading lists\r 50%\rE: No space, token=GEHEIM\n"}]
    ) as it:
        rctx = it.core.context(None, "pkg.apt.refresh")
        made = await rctx.job("Refresh", ["apt-get", "update"], env={"LC_ALL": "C"})
        assert it.argvs() == [["apt-get", "update"]]
        await it.settle(lambda: job(it, made["id"])["state"] == "failed")
        assert job(it, made["id"])["line"] == "E: No space, token=***"


@scenario
async def test_a_job_outlives_vpc_root_and_is_found_again(lab, tmp_path, monkeypatch):
    slow = tmp_path / "worker.py"
    slow.write_text(
        "import time\nprint('row {\"a\": 1}', flush=True)\ntime.sleep(2)\nprint('row {\"a\": 2}')\nprint('last')"
    )
    monkeypatch.setattr(jobs, "WORKER", slow)
    async with lab() as it:
        rctx = it.core.context(None, "rfiles.search")
        made = await rctx.job("Search", ["/usr/bin/python3", str(slow)], parse=parse)
        await it.settle(lambda: job(it, made["id"]).get("rows") == [{"a": 1}])
        await it.again()
        assert job(it, made["id"])["state"] == "running"
        await it.settle(lambda: job(it, made["id"])["state"] == "done")
        assert job(it, made["id"])["rows"] == [{"a": 1}, {"a": 2}] and job(it, made["id"])["line"] == "last"


@scenario
async def test_cancel_ends_the_whole_group(lab, tmp_path, monkeypatch):
    slow = tmp_path / "worker.py"
    slow.write_text("import subprocess, os\nprint(os.getpid(), flush=True)\nsubprocess.run(['sleep', '60'])")
    monkeypatch.setattr(jobs, "WORKER", slow)
    async with lab() as it:
        phone = await it.ready()
        install(it, "rfiles.du", lambda rctx, args: rctx.job("Sizes", ["/usr/bin/python3", str(slow)]))
        made = (await phone.act("rfiles.du", {"path": "/"}))["result"]["job"]
        await it.settle(lambda: job(it, made)["line"].isdigit())
        pid = int(job(it, made)["line"])
        await phone.act("job.cancel_root", {"id": made})
        assert job(it, made)["state"] == "cancelled"
        await it.settle(lambda: not os.path.exists(f"/proc/{pid}"))
        await refused(phone.act("job.cancel_root", {"id": made}), "refused")
        await refused(phone.act("job.cancel_root", {"id": "nothing"}), "not_found")
        await it.settle(lambda: list(it.core.jobs.folder.glob("*.rc")))
        await it.again()
        await it.settle(lambda: job(it, made)["state"] == "cancelled")


@scenario
async def test_a_thousand_rows_are_enough(lab, tmp_path):
    for number in range(1005):
        (tmp_path / f"needle{number}").touch()
    async with lab() as it:
        made = await search(tmp_path)(it.core.context(None, "rfiles.search"), {})
        await it.settle(lambda: job(it, made["id"])["state"] != "running", 20)
        done = job(it, made["id"])
        assert (len(done["rows"]), done["line"], done["state"]) == (1000, "More than 1,000", "done")


@scenario
async def test_ended_jobs_go_after_an_hour_and_their_files_with_them(lab):
    async with lab() as it:
        for _ in range(3):
            await it.core.context(None, "pkg.apt.refresh").job("Refresh", ["apt-get", "update"])
        await it.settle(lambda: all(j["state"] == "done" for j in it.core.jobs.all()))
        it.pass_time(3700)
        it.core.jobs.sweep()
        assert it.core.jobs.all() == [] and list(it.core.jobs.folder.iterdir()) == []


@scenario
async def test_a_parse_that_could_not_be_found_again_is_refused(lab):
    async with lab() as it:
        with pytest.raises(ValueError):
            await it.core.context(None, "pkg.apt.refresh").job("x", ["apt-get"], parse=lambda line: {})


def test_the_program_of_the_unit_keeps_the_output_small_and_writes_the_end(tmp_path, monkeypatch):
    monkeypatch.setattr(jobrun, "OUTPUT_MAX", 1000)
    for number, (argv, rc) in enumerate(
        ((["seq", "1", "100000"], "0"), (["false"], "1"), (["no-such-program"], "127"), (["/bin/sh", "-c", "x"], "127"))
    ):
        name = f"j{number:012x}"
        (tmp_path / f"{name}.json").write_text(json.dumps({"argv": argv, "env": {}}))
        assert jobrun.main(tmp_path, name) == 0
        assert (tmp_path / f"{name}.rc").read_text() == rc
        assert (tmp_path / f"{name}.out").stat().st_size <= 1000
    assert jobrun.main(tmp_path, "../x") == 2


# the runner itself, with real harmless programs


@pytest.fixture
def run(tmp_path):
    return runner.Runner(types.SimpleNamespace(record=False, fixtures=None, state_dir=tmp_path))


def test_a_command_gets_nothing_of_our_environment(run, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "GEHEIM")
    assert run(["env"], env={"X": "1"}) == (
        0,
        "PATH=/usr/sbin:/usr/bin\nHOME=/root\nLANG=C.UTF-8\nLC_ALL=C.UTF-8\nX=1\n",
        "",
    )
    assert run(["cat"], input="in")[1] == "in" and run(["cat"])[1] == ""


@pytest.mark.parametrize(
    "name", ["/tmp/x", "./ls", "../bin/ls", "no-such-program", "/usr/bin/../../tmp/x", "/usr/local/bin/x", ""]
)
def test_only_programs_of_the_system(run, name):
    with pytest.raises(VpcError):
        run([name])


def test_a_program_that_others_could_write_does_not_run(run, tmp_path):
    (tmp_path / "ls").symlink_to("/usr/bin/true")
    for name in (str(tmp_path / "ls"), f"/usr/bin/..{tmp_path}/ls"):
        with pytest.raises(VpcError) as caught:
            run([name])
        assert caught.value.code == "not_supported"


def test_a_command_that_hangs_is_ended_with_all_that_it_started(run, tmp_path):
    begun = time.monotonic()
    with pytest.raises(VpcError) as caught:
        run(["sh", "-c", f"sleep 50 >/dev/null 2>&1 & echo $! > {tmp_path}/pid; sleep 50"], timeout=0.5)
    assert caught.value.code == "timeout" and time.monotonic() - begun < 5
    child = Path("/proc", (tmp_path / "pid").read_text().strip(), "stat")
    for _ in range(50):
        try:
            if child.read_text().rsplit(")", 1)[1].split()[0] == "Z":
                return
        except (FileNotFoundError, ProcessLookupError):
            return  # gone, also between the two lines of one look
        time.sleep(0.02)
    raise AssertionError("what it had started goes on")


@scenario
async def test_what_goes_to_a_command_as_input_is_not_recorded(lab):
    async with lab() as it:
        await it.core.context().run(["chpasswd"], input="user:GEHEIM")
        assert "GEHEIM" not in (it.core.config.state_dir / "exec.log").read_text()
        assert it.argvs() == [["chpasswd"]]


@scenario
async def test_a_command_ends_when_nobody_waits_for_it_any_more(lab):
    """A change that took too long is undone; its command must not go on beside that."""
    async with lab(record=False) as it:
        before, seconds = time.monotonic(), f"47.{os.getpid()}"      # no other test run has just this one

        def sleeps() -> bool:
            return any(line.endswith(f"sleep\0{seconds}\0".encode()) for line in _command_lines())

        running = asyncio.ensure_future(it.core.context().run(["sleep", seconds]))
        await it.settle(sleeps)
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(running, 0.3)
        await it.settle(lambda: not sleeps())
        assert time.monotonic() - before < 10


def _command_lines() -> list[bytes]:
    found = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            found.append(path.read_bytes())
        except OSError:
            pass
    return found
