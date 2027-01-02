"""A stand ends its own tmux servers, the next start ends what a killed run has left, and no other server is touched."""
import asyncio
import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import stand_servers
from client import Device
from stack import PIN, Stack

HERE = Path(__file__).resolve().parent
pytestmark = pytest.mark.skipif(not shutil.which("go"), reason="the front and the door are built with Go")


def tmux_of(folder: Path) -> list[str]:
    """The tmux programs that serve the stand of `folder`, read by the test's own look at /proc."""
    found = []
    for proc in Path("/proc").glob("[0-9]*"):
        with contextlib.suppress(OSError):
            words = (proc / "cmdline").read_bytes().split(b"\0")
            if words[0].endswith(b"tmux") and any(folder.name.encode() in word for word in words):
                found.append(proc.name)
    return found


def tmux(*args: str) -> int:
    plain = {key: value for key, value in os.environ.items() if key not in ("TMUX", "TMUX_TMPDIR")}
    return subprocess.run(["tmux", "-f", "/dev/null", *args], env=plain, capture_output=True, timeout=10).returncode


def socket_file(name: str) -> Path:
    return Path(f"/tmp/tmux-{os.getuid()}") / name               # where `tmux -L <name>` puts it


def session(*server: str) -> None:
    assert tmux(*server, "new-session", "-d", "sleep", "120") == 0       # gone by itself should a run die here


async def open_a_terminal(stack: Stack) -> None:
    async with Device(stack) as phone:
        await phone.connect()
        await phone.pair((await asyncio.to_thread(phone.pc.admin, "pair"))["code"])
        await phone.auth()
        await phone.ask("unlock", seal=phone.seal(pin=PIN))
        answer = await phone.ask("req", act="term.new", args={"cols": 80, "rows": 24})
        assert answer["ok"], answer


def test_which_tmux_is_of_a_stand_and_which_stand_is_dead(tmp_path):
    ours = Path("/tmp/vpceab_12")
    for argv, tmpdir, folder in (
            (["/usr/bin/tmux", "-u", "-S", f"{ours}/mercy/agent/term.sock", "start-server"], "", ours),
            (["tmux", "-L", f"vpce-{ours.name}-mercy", "new-session"], "", ours),
            (["tmux"], f"{ours}/mercy/tmux", ours),                             # typed in a terminal of a stand
            (["tmux", "-L", "claude-rc", "capture-pane", "-S", "-200"], "", None),
            (["tmux"], "", None),                                               # the default one
            (["tmux", "-S", "/tmp/tmux-1000/default"], "", None),
            (["tmux", "-S", f"{tmp_path}/vpce/term.sock"], "", None),
            (["tmux", "-S", "/run/vpc/term.sock"], f"{ours}/mercy/tmux", None)):
        assert stand_servers.folder_of(argv, tmpdir) == folder, argv
    assert stand_servers.dead(tmp_path / "gone")
    assert not stand_servers.dead(tmp_path)             # no mark: a stand of before may run in it
    held = stand_servers.hold(tmp_path)
    assert not stand_servers.dead(tmp_path)
    held.close()
    assert stand_servers.dead(tmp_path)


def test_the_end_of_a_stand_ends_its_tmux_servers_also_after_a_failure():
    with pytest.raises(ZeroDivisionError), Stack(names=("mercy",)) as stack:
        folder = stack.dir
        asyncio.run(asyncio.wait_for(open_a_terminal(stack), 60))
        session("-L", stack.claude_socket("mercy"))             # and one of its claude parts
        assert len(tmux_of(folder)) >= 2
        raise ZeroDivisionError
    assert tmux_of(folder) == []


def test_the_next_start_ends_what_a_killed_run_left_and_nothing_else(tmp_path):
    elsewhere = (["-S", str(tmp_path / "own.sock")], ["-L", f"no-stand-{os.getpid()}"])
    for server in elsewhere:
        session(*server)
    killed = left = None
    try:
        with Stack(names=("mercy",)) as living:
            session("-S", str(living.pcs["mercy"].dir / "agent/term.sock"))
            killed = subprocess.Popen([sys.executable, "-B", str(HERE / "stack.py"), "--pcs", "mercy"],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            left = Path(json.loads(killed.stdout.readline())["pcs"]["mercy"]["dir"]).parent
            session("-S", str(left / "mercy/agent/term.sock"))
            session("-L", f"vpce-{left.name}-mercy")
            session("-L", f"vpce-{living.dir.name}-mercy")
            killed.kill()
            killed.wait()
            assert len(tmux_of(left)) == 2 and socket_file(f"vpce-{left.name}-mercy").is_socket()
            with Stack(names=("mercy",)):
                assert tmux_of(left) == []
                assert not socket_file(f"vpce-{left.name}-mercy").exists()
                assert tmux_of(living.dir) and socket_file(f"vpce-{living.dir.name}-mercy").is_socket()
                assert [tmux(*server, "has-session") for server in elsewhere] == [0, 0]
        assert not socket_file(f"vpce-{living.dir.name}-mercy").exists()     # its own end takes it away
    finally:
        for server in elsewhere:
            tmux(*server, "kill-server")
        socket_file(elsewhere[1][1]).unlink(missing_ok=True)        # tmux leaves the file of a killed server
        if killed:
            killed.kill()
            killed.wait()
        if left:                                # the folder of the killed stand: nobody else takes it away
            shutil.rmtree(left, ignore_errors=True)
