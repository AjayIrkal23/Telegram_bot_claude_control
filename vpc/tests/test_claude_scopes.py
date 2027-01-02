"""A session that the app has started stays when vpc-agent ends (contracts 21). A program in a systemd scope of its own stands
in for the agent, and systemd ends that scope with everything in it, as it does with a service. And no empty scope stays."""
import asyncio
import json
import os
import signal
import subprocess
import sys
import textwrap
import time
import types
import uuid
from pathlib import Path

from vpc.agent.claude import bot
from vpc.agent.context import VpcError
from vpc.tests.data.claude.world import CMD, home  # noqa: F401

ROOT = Path(__file__).resolve().parents[2]
AGENT = textwrap.dedent("""
    import asyncio, json, sys, types
    from vpc.agent.claude import bot
    ctx = types.SimpleNamespace(pc="mercy", config=json.loads(sys.argv[1]))
    print(json.dumps(asyncio.run(bot.call(ctx, "open_chat", 60, path=sys.argv[2], chat=None))), flush=True)
    sys.stdin.read()
""")


def systemctl(*args: str) -> str:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=60, check=False).stdout


def cgroup(pid: str) -> str:
    return Path(f"/proc/{pid}/cgroup").read_text()


def test_it_outlives_the_agent(home):  # noqa: F811
    unit = f"vpct-agent-{uuid.uuid4().hex[:6]}.scope"
    config = {"projects_roots": [str(home.code)], "bot": {"claude_cmd": CMD}}
    folder = str(home.code / "GO_UDP")
    env = {**os.environ, "PYTHONPATH": str(ROOT), "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}
    agent = subprocess.Popen(["/usr/bin/systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}", "--", sys.executable, "-c",
                              AGENT, json.dumps(config), folder], env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        started = json.loads(agent.stdout.readline())
        assert started["url"] and unit in cgroup(str(agent.pid))
        server, pane = (home.tmux("display-message", "-p", "-t", "=rc-GO_UDP:", what).strip() for what in ("#{pid}", "#{pane_pid}"))
        assert unit not in cgroup(server) + cgroup(pane) and "vpc-claude-" in cgroup(server)
        home.scopes.append(cgroup(server).strip().rpartition("/")[2])
        # Not waited for: where the inotify watches are nearly used up, systemd may never hear that a scope has emptied.
        systemctl("stop", "--no-block", unit)
        assert agent.wait(30) == -signal.SIGTERM
        time.sleep(0.5)
    finally:
        agent.kill()
        agent.wait()
    assert os.path.exists(f"/proc/{pane}")
    asked = subprocess.run([sys.executable, "-E", "-s", "-B", str(bot.PROGRAM)], input='{"op": "running", "args": {}}', text=True, capture_output=True, check=True,
                           env={"HOME": str(home.path), "PATH": "/usr/bin:/bin", "CLAUDE_RC_SOCKET": home.socket}, timeout=20)
    row, = json.loads(asked.stdout)["ok"]
    assert (row["name"], row["folder"], row["dead"], row["url"]) == ("rc-GO_UDP", folder, False, started["url"])


def link_of_a_start(home) -> str:  # noqa: F811
    ctx = types.SimpleNamespace(pc="mercy", config={"projects_roots": [str(home.code)], "bot": {"claude_cmd": CMD}})
    return asyncio.run(bot.call(ctx, "open_chat", 60, path=str(home.code / "GO_UDP"), chat=None))["url"]


def test_a_scope_that_has_emptied_is_taken_away(home, tmp_path, monkeypatch):  # noqa: F811
    """systemd learns from a file watch that one has emptied. A PC that has none left would keep a unit for each start and each
    login. The scopes and systemd are real; only the kernel's word that nothing runs in the first one comes from the test."""
    monkeypatch.setattr(bot, "CGROUPS", str(tmp_path / "cgroup"))
    programs = []
    try:
        for populated in (0, 1):
            home.scopes.append(name := f"vpc-claude-{uuid.uuid4().hex[:8]}.scope")
            programs.append(subprocess.Popen([*bot.scope(name, 0), "sh", "-c", "echo up; exec sleep 60"], text=True, stdout=subprocess.PIPE,
                                             env={**os.environ, "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}))
            assert programs[-1].stdout.readline() == "up\n"
            group = tmp_path / f"cgroup{systemctl('show', '-p', 'ControlGroup', '--value', name).strip()}"
            group.mkdir(parents=True)
            (group / "cgroup.events").write_text(f"populated {populated}\nfrozen 0\n")
        assert link_of_a_start(home)
        emptied, lives = programs
        assert emptied.wait(10) == -signal.SIGTERM
        assert lives.poll() is None and home.sessions() == ["rc-GO_UDP"]
    finally:
        for program in programs:
            program.kill()
            program.wait()


def test_a_start_does_not_fail_because_systemd_does_not_answer(home, monkeypatch):  # noqa: F811
    real, asked = bot.run, []

    async def run(argv, *rest, **more):
        if argv[0] != "systemctl":
            return await real(argv, *rest, **more)
        asked.append(argv)
        raise VpcError("timeout", "systemctl did not answer within 5 s.")
    monkeypatch.setattr(bot, "run", run)
    assert link_of_a_start(home) and asked
