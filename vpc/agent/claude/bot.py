"""The bot's program: `python agent.py`, one JSON request on stdin, one JSON answer as the last line, only what its OPS name.

What may start the tmux server of the sessions runs in a systemd scope of its own: that server stays in the cgroup of whoever
started it, and would end with vpc-agent, and every session of his with it. The timeout of a call ends the program, never the
server, which has left its process group."""
import json
import os
import secrets
import sys
from pathlib import Path

from ..config import testing
from ..context import VpcError
from ..env import run
from ..term.terminals import Terminals, scope

PROGRAM = Path(__file__).resolve().parents[3] / "agent.py"          # beside the package vpc, installed and in the source tree
STARTS_TMUX = frozenset(("open_chat", "login", "github_login"))
HANDED_ON = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "PATH", "XDG_RUNTIME_DIR")
LONGEST = 300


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


async def call(ctx, op: str, seconds: float = 20, /, **args):
    """The result of the bot's OPS[op] on this PC, or a VpcError with its error as one sentence."""
    own = [sys.executable, "-E", "-s", "-B", str(PROGRAM)]
    if op in STARTS_TMUX:
        own = [*scope(f"vpc-claude-{secrets.token_hex(4)}.scope", await Terminals._version()), *own]
    try:
        _, out, err = await run(own, json.dumps({"op": op, "args": args}), seconds, _environment(ctx.config))
    except VpcError as error:
        if error.code != "timeout":
            raise
        raise VpcError("timeout", f"Claude on {ctx.pc} did not answer within {seconds:g} s.") from None
    try:
        answer = json.loads(out.splitlines()[-1])
    except (IndexError, ValueError):                                # it did not even start: its last line says why
        answer = {"error": (err.strip().splitlines() or [""])[-1]}
    if not isinstance(answer, dict) or "ok" not in answer:
        raise VpcError("failed", _sentence(answer.get("error") if isinstance(answer, dict) else ""))
    return answer["ok"]
