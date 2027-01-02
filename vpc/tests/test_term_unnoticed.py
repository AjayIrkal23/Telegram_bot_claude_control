"""A program that has ended while tmux did not notice. tmux 3.2a (Ubuntu 22.04) misses it now and then: the pane is dead
and has no status, the program stays uncollected, and the app would wait for the end for ever."""
import asyncio
import os
import re
import subprocess

from vpc.agent import env
from vpc.agent.term.terminals import CONF
from vpc.agent.term.tmux import OWN, Tmux


def a_tmux(monkeypatch, pid: int, collect):
    """A tmux that says of one pane: dead, without a status, until `run-shell` makes it look after its programs."""
    asked, status = [], [""]

    async def run(argv, stdin=None, timeout=20, environment=None):
        asked.append(argv[argv.index("-S") + 2])
        if asked[-1] == "run-shell":
            collect()
            status[0] = "3"
            return 0, "", ""
        mark = re.search(r"[0-9a-f]{32}", argv[-1])[0]
        own = dict.fromkeys(OWN, "0") | {"pane_dead": "1", "pane_dead_status": status[0], "pane_pid": str(pid)}
        return 0, "\t".join(own.values()) + f"{mark}sh{mark}/{mark}{mark}\n", ""
    monkeypatch.setattr(env, "run", run)
    return asked


def test_it_is_made_to_look(monkeypatch):
    ended = subprocess.Popen(["true"])
    try:
        os.waitid(os.P_PID, ended.pid, os.WEXITED | os.WNOWAIT)         # ended, and left uncollected on purpose
        asked = a_tmux(monkeypatch, ended.pid, ended.wait)
        row, = asyncio.run(Tmux("-S", "/nowhere").panes())
        assert row["pane_dead_status"] == "3" and asked == ["list-panes", "run-shell", "list-panes"]
    finally:
        ended.wait()


def test_one_that_a_signal_ended_has_no_status_and_nothing_is_started_for_it(monkeypatch):
    gone = subprocess.Popen(["true"])
    gone.wait()
    asked = a_tmux(monkeypatch, gone.pid, lambda: None)
    row, = asyncio.run(Tmux("-S", "/nowhere").panes())
    assert row["pane_dead_status"] == "" and "run-shell" not in asked


def test_every_program_that_ends_says_with_what(tmp_path):
    """The real tmux, one program after the other, as with `exit` in a terminal that nothing else happens around."""
    async def run():
        tmux = Tmux("-S", f"{tmp_path}/s", "-f", str(CONF))
        silent = []
        try:
            for number in range(60):
                name = f"n{number}"
                await tmux("new-session", "-d", "-s", name, "sh", "-c", "sleep 0.02; exit 3",
                           ";", "set-option", "-t", f"={name}:", "remain-on-exit", "on")
                for _ in range(100):
                    pane = next(pane for pane in await tmux.panes() if pane["session_name"] == name)
                    if pane["pane_dead_status"]:
                        break
                    await asyncio.sleep(0.005)
                if pane["pane_dead_status"] != "3":
                    silent.append(name)
                await tmux("kill-session", "-t", f"={name}")
        finally:
            await tmux.run("kill-server")
        assert not silent
    asyncio.run(run())
