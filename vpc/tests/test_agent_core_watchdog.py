"""The sign of life for systemd. The test stands in for systemd: a socket of its own, and a kill when nothing comes."""
import asyncio
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from vpc.agent.watchdog import Systemd

REPO = Path(__file__).resolve().parents[2]
# main.py with one area: it makes a change that waits for Keep, and with BLOCK it then blocks the event loop
PROGRAM = '''
import asyncio, os, sys, time, types
sys.path.insert(0, os.environ["VPCT_REPO"])
from vpc.agent import main
from vpc.agent.areas import Areas

VALUE = os.environ["VPCT_VALUE"]
area = types.ModuleType("vpc.agent.areas.vpct_block")

def write(text):
    with open(VALUE, "w") as file:
        file.write(text)

async def restore(ctx, saved):
    write(saved)

async def setup(app):
    async def change():
        await app.ctx.guard("rev-a", "Text size", 60, lambda: "old", lambda: write("new"), restore)
        while open(VALUE).read() != "new":
            await asyncio.sleep(0.02)
        await asyncio.sleep(0.1)
        time.sleep(3600)
    if "NOTIFY_SOCKET" in os.environ:
        write("a child could speak for the agent")
    elif "BLOCK" in os.environ:
        app.spawn(change())

restore.__module__ = area.__name__
area.restore, area.setup = restore, setup
sys.modules[area.__name__] = area
main.Areas = lambda: Areas({"block": area})
main.main()
'''


@pytest.fixture
def world():
    folder = Path(tempfile.mkdtemp(prefix="vpca"))
    systemd = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    systemd.bind(str(folder / "notify"))
    (folder / "value").write_text("old")
    (folder / "agent.json").write_text(json.dumps({
        "pc": "mercy", "host": "pc.docketrun.in", "state_dir": str(folder), "root_socket": f"{folder}/root.sock",
        "web_root": str(folder)}))
    started = []

    def start(**more) -> subprocess.Popen:
        env = {"PATH": "/usr/bin:/bin", "HOME": str(folder), "VPC_TEST": "1", "PYTHONDONTWRITEBYTECODE": "1",
               "VPC_AGENT_CONFIG": str(folder / "agent.json"), "VPCT_REPO": str(REPO),
               "VPCT_VALUE": str(folder / "value"), "NOTIFY_SOCKET": str(folder / "notify"), "WATCHDOG_USEC": "1000000"}
        started.append(subprocess.Popen([sys.executable, "-c", PROGRAM], env=env | more, stderr=subprocess.DEVNULL))
        return started[-1]
    yield folder, systemd, start
    for program in started:
        program.kill()
        program.wait()
    systemd.close()
    shutil.rmtree(folder)


def test_a_blocked_loop_is_started_again_and_the_change_goes_back(world):
    folder, systemd, start = world
    systemd.settimeout(10)
    program = start(BLOCK="1")
    assert systemd.recv(100) == b"READY=1" and (folder / "ctl.sock").exists()       # it serves by then
    systemd.settimeout(1)                                                           # WATCHDOG_USEC
    signs = 0
    with pytest.raises(TimeoutError):
        while True:
            assert systemd.recv(100) == b"WATCHDOG=1"
            signs += 1
    assert signs >= 2 and (folder / "value").read_text() == "new"                   # alive until it was blocked
    assert program.poll() is None                                                   # without systemd: for ever
    program.kill()
    program.wait()
    systemd.settimeout(10)
    program = start()
    assert systemd.recv(100) == b"READY=1"
    end = time.monotonic() + 5
    while (folder / "value").read_text() != "old" and time.monotonic() < end:
        time.sleep(0.02)
    assert (folder / "value").read_text() == "old"
    systemd.settimeout(1)
    assert [systemd.recv(100) for _ in range(4)] == [b"WATCHDOG=1"] * 4
    program.send_signal(signal.SIGTERM)
    assert program.wait(10) == 0


def test_what_systemd_says():
    def made(**env) -> tuple[Systemd, dict]:
        return Systemd(env), env
    systemd, left = made(NOTIFY_SOCKET="@x/y", WATCHDOG_USEC="20000000", WATCHDOG_PID=str(os.getpid()), OTHER="1")
    assert (systemd.address, systemd.every, left) == ("\0x/y", 10.0, {"OTHER": "1"})
    assert made(NOTIFY_SOCKET="/run/x", WATCHDOG_USEC="20000000", WATCHDOG_PID="1")[0].every == 0   # another process
    assert made(NOTIFY_SOCKET="/run/x", WATCHDOG_USEC="soon")[0].every == 0
    for env in ({}, {"WATCHDOG_USEC": "20000000"}, {"NOTIFY_SOCKET": "vsock:2:1"}):
        nothing = made(**env)[0]
        assert nothing.address == ""
        nothing.say("READY=1")
        asyncio.run(asyncio.wait_for(nothing.alive(), 1))                            # ends at once
    made(NOTIFY_SOCKET="/no/such/socket")[0].say("READY=1")                          # nobody there: nobody hurt
