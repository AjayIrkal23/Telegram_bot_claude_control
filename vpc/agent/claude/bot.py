"""The bot's program: `python agent.py`, one JSON request on stdin, one JSON answer as the last line, only what its OPS name.

What may start the tmux server of the sessions runs in a systemd scope of its own: that server stays in the cgroup of whoever
started it, and would end with vpc-agent, and every session of his with it. The timeout of a call ends the program, never the
server, which has left its process group."""
import json
import logging
import os
import secrets
import sys
from pathlib import Path

from ...common.files.paths import shown
from ..config import testing
from ..context import VpcError
from ..env import run
from ..term.terminals import Terminals, scope

log = logging.getLogger("vpc.agent")
PROGRAM = Path(__file__).resolve().parents[3] / "agent.py"          # beside the package vpc, installed and in the source tree
STARTS_TMUX = frozenset(("open_chat", "login", "github_login"))
HANDED_ON = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "PATH", "XDG_RUNTIME_DIR")
LONGEST = 300
CGROUPS = "/sys/fs/cgroup"


def _environment(config: dict) -> dict:
    """Its settings come from agent.json and nothing else from the agent: tmux keeps what it was started with for good."""
    bot = config.get("bot") or {}
    settings = {"PROJECTS_ROOT": ":".join(config.get("projects_roots") or ()), "CLAUDE_CMD": bot.get("claude_cmd"),
                "GITHUB_SCOPES": bot.get("github_scopes"),
                "CLAUDE_RC_SOCKET": os.environ.get("CLAUDE_RC_SOCKET") if testing() else None}
    own = {key: os.environ[key] for key in HANDED_ON if key in os.environ}
    return {"XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"} | own | {key: value for key, value in settings.items() if value}


def _sentence(text) -> str:
    return " ".join(str(text or "").split())[:LONGEST] or "It did not work, and nothing says why."


def _emptied(unit: dict) -> bool:
    """A scope that runs has had its program, and nobody else comes into it: when it is empty after that, it stays empty."""
    try:
        return unit.get("SubState") == "running" and "populated 0" in Path(f"{CGROUPS}{unit['ControlGroup']}/cgroup.events").read_text()
    except (OSError, KeyError):
        return False


async def _tidy(env: dict) -> None:
    """Takes away the scopes that have emptied. systemd does it by itself, but it learns of it from a file watch: a PC whose
    watches are used up would keep a unit for each start and each login. What fails here is done by the next start."""
    systemctl = ["systemctl", "--user"]
    try:
        _, out, _ = await run([*systemctl, "show", "-p", "Id,SubState,ControlGroup", "vpc-claude-*.scope"], timeout=5, env=env)
        units = [dict(line.split("=", 1) for line in block.splitlines() if "=" in line) for block in out.split("\n\n")]
        if names := [unit["Id"] for unit in units if _emptied(unit)]:
            await run([*systemctl, "stop", "--no-block", *names], timeout=5, env=env)
    except (VpcError, OSError):
        pass


async def call(ctx, op: str, seconds: float = 20, /, **args):
    """The result of the bot's OPS[op] on this PC, or a VpcError with its error as one sentence."""
    own, env = [sys.executable, "-E", "-s", "-B", str(PROGRAM)], _environment(ctx.config)
    if op in STARTS_TMUX:
        own = [*scope(f"vpc-claude-{secrets.token_hex(4)}.scope", await Terminals._version()), *own]
    try:
        _, out, err = await run(own, json.dumps({"op": op, "args": args}), seconds, env)
    except VpcError as error:
        if error.code != "timeout":
            raise
        raise VpcError("timeout", f"Claude on {ctx.pc} did not answer within {seconds:g} s.") from None
    if op in STARTS_TMUX:
        await _tidy(env)
    try:
        answer = json.loads(out.splitlines()[-1])
    except (IndexError, ValueError):                                # it did not even start: its last line says why
        answer = {"error": (err.strip().splitlines() or [""])[-1]}
    if not isinstance(answer, dict) or "ok" not in answer:
        said = answer if isinstance(answer, dict) else {}
        if folder := said.get("folder"):        # `project_folders.Unreadable`: the words of the system stay in the log
            log.error("%s: %s", op, said.get("log"))
            raise VpcError("failed", f"{ctx.pc} could not read the folders of your projects.", {"folder": shown(folder)})
        raise VpcError("failed", _sentence(said.get("error")))
    return answer["ok"]
