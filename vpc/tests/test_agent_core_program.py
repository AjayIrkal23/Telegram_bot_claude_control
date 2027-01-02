"""The door as a child, Turn off virtual PC, and the program as systemd starts it."""
import asyncio
import json
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest
from test_agent_core_chat import chat
from test_agent_core_jobs import JOBS, _alive
from test_agent_core_rootchanges import DOOR
from test_agent_core_world import World, eventually

from vpc.agent import app


def test_the_door_is_started_again(tmp_path, monkeypatch):
    door, log = tmp_path / "door", tmp_path / "log"
    door.write_text(DOOR)
    door.chmod(0o755)
    monkeypatch.setenv("VPCT_DOOR", str(log))

    async def run():
        async with World(door_bin=str(door), door_args=["--test-cert", "c"]) as w:
            await eventually(lambda: w.app.door.links == 6)
            assert log.read_text().splitlines()[0] == f"start --config {w.dir}/agent.json --test-cert c"
            w.app.door.proc.kill()
            await eventually(lambda: w.app.door.links == 0)
            assert (await chat(w, "status"))["ok"]["links"] == 0
            await eventually(lambda: w.app.door.links == 6, 4)
            assert log.read_text().count("start") == 2
            pid = w.app.door.proc.pid
        assert not _alive(pid)
        # a door that is not there does not hold the agent up
        async with World(door_bin="/no/such/door") as w:
            assert (await w.browser()).ready
    asyncio.run(run())


def test_turn_off(tmp_path, monkeypatch):
    door, log = tmp_path / "door", tmp_path / "log"
    door.write_text(DOOR)
    door.chmod(0o755)
    monkeypatch.setenv("VPCT_DOOR", str(log))

    async def run():
        async with World(door_bin=str(door), areas=JOBS) as w:
            await eventually(lambda: w.app.door.links == 6)
            b, stranger = await w.browser(unlocked=True), await w.visitor()
            job = w.app.ctx.jobs.command("Sleep", ["/bin/sleep", "303"])
            w.root.off = True
            w.root.event("off")
            assert (await b.kind("locked"))["reason"] == "off"
            assert await b.closed() == 4001 and await stranger.closed() == 4001
            await eventually(lambda: w.app.door.links == 0 and log.read_text().endswith("end\n"))
            assert job["state"] == "running"                    # programs go on
            assert (await chat(w, "page"))["ok"] == {"host": "pc.docketrun.in", "up": False}
            with pytest.raises(Exception, match="503"):
                await w.socket()
            await asyncio.sleep(1.2)
            assert log.read_text().count("start") == 1          # nobody starts it again, a new agent neither
            await w.restart()
            await asyncio.sleep(0.2)
            assert log.read_text().count("start") == 1
            w.root.off = False
            w.root.event("on")
            await eventually(lambda: w.app.door.links == 6)
            await w.browser()
    asyncio.run(run())


@pytest.mark.parametrize("why, code", [("off", 4001), ("stop", 1012)])
def test_everybody_hears_why_before_the_door_closes(tmp_path, monkeypatch, why, code):
    """The door cuts everybody when it ends, also what it has not passed on yet."""
    door, log = tmp_path / "door", tmp_path / "log"
    door.write_text(DOOR)
    door.chmod(0o755)
    monkeypatch.setenv("VPCT_DOOR", str(log))
    monkeypatch.setattr(app, "LAST_WORDS", 2)

    async def run():
        async with World(door_bin=str(door)) as w:
            await eventually(lambda: w.app.door.links == 6)
            b, stranger = await w.browser(unlocked=True), await w.visitor()
            if why == "off":
                w.root.event("off")
            ending = asyncio.ensure_future(w.app.stop() if why == "stop" else asyncio.sleep(0))
            assert await b.closed() == code and await stranger.closed() == code
            await asyncio.sleep(0.3)
            assert w.app.door.runs and not log.read_text().endswith("end\n")
            with pytest.raises(Exception, match="503"):         # and nobody comes in meanwhile
                await w.socket()
            await eventually(lambda: log.read_text().endswith("end\n"))
            await ending
            if why == "off":                                    # with nobody there it closes at once
                w.root.event("on")
                await eventually(lambda: w.app.door.links == 6)
                began = time.monotonic()
                w.root.event("off")
                await eventually(lambda: not w.app.door.runs)
                assert time.monotonic() - began < 1.5
    asyncio.run(run())


@pytest.mark.parametrize("says", ['{"links": Infinity}', '{"links": "many"}', "x" * 100_000])
def test_a_door_that_talks_nonsense_is_not_given_up(tmp_path, monkeypatch, says):
    door, log = tmp_path / "door", tmp_path / "log"
    door.write_text(DOOR.replace("for line in", f"print({says!r} if open(log.name).read().count('start') == 1 else '', "
                                                "flush=True)\nfor line in"))
    door.chmod(0o755)
    monkeypatch.setenv("VPCT_DOOR", str(log))

    async def run():
        async with World(door_bin=str(door)) as w:
            await eventually(lambda: w.app.door.links == 6)
            if len(says) < 1000:                                # it goes on as if nothing had been said
                await asyncio.sleep(0.2)
                assert log.read_text().count("start") == 1 and w.app.door.links == 6
                w.app.door.proc.kill()
            await eventually(lambda: log.read_text().count("start") == 2 and w.app.door.links == 6)
    asyncio.run(run())


def test_the_program(tmp_path):
    """main.py as systemd starts it: a second one gives up, SIGTERM ends it, nothing stays."""
    folder = tempfile.mkdtemp(prefix="vpca")
    path = Path(folder, "agent.json")
    path.write_text(json.dumps({"pc": "mercy", "host": "pc.docketrun.in", "shared": False, "origins": [],
                                "state_dir": folder, "root_socket": f"{folder}/root.sock", "web_root": folder}))
    main = Path(__file__).resolve().parents[1] / "agent" / "main.py"
    environment = {"PATH": "/usr/bin:/bin", "HOME": folder, "VPC_TEST": "1", "VPC_AGENT_CONFIG": str(path),
                   "PYTHONDONTWRITEBYTECODE": "1"}
    first = subprocess.Popen([sys.executable, str(main)], env=environment, stderr=subprocess.PIPE, text=True)
    try:
        for _ in range(100):
            if Path(folder, "ctl.sock").exists():
                break
            time.sleep(0.05)
        second = subprocess.run([sys.executable, str(main)], env=environment, capture_output=True, text=True,
                                timeout=10)
        assert second.returncode == 1 and "runs already" in second.stderr
        first.send_signal(signal.SIGTERM)
        assert first.wait(10) == 0
        assert "core" in first.stderr.read()
        assert not Path(folder, "ctl.sock").exists() and not Path(folder, "agent.sock").exists()
    finally:
        first.kill()
        first.wait()
        shutil.rmtree(folder)
