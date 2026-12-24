"""A session that the app has started stays when vpc-agent ends (contracts 21). A program in a systemd scope of its own stands
in for the agent, and systemd ends that scope with everything in it, as it does with a service."""
import json
import os
import subprocess
import sys
import textwrap
import time
import uuid
from pathlib import Path

from vpc.agent.claude import bot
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
        systemctl("stop", unit)
        agent.wait(30)
        time.sleep(0.5)
    finally:
        agent.kill()
        agent.wait()
    assert os.path.exists(f"/proc/{pane}")
    asked = subprocess.run([sys.executable, "-E", "-s", "-B", str(bot.PROGRAM)], input='{"op": "running", "args": {}}', text=True, capture_output=True, check=True,
                           env={"HOME": str(home.path), "PATH": "/usr/bin:/bin", "CLAUDE_RC_SOCKET": home.socket}, timeout=20)
    row, = json.loads(asked.stdout)["ok"]
    assert (row["name"], row["folder"], row["dead"], row["url"]) == ("rc-GO_UDP", folder, False, started["url"])
