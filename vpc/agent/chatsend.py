"""Sends files of this PC into the chat (contracts 22.5), message by message, with the bot's own program, as long as
whoever asked for it is still allowed to. `areas/chatfiles.py` says who that is."""
import asyncio
import json
import os
import sys
from itertools import zip_longest
from pathlib import Path

import chatfiles  # the bot's own module, which lies beside the package vpc

from ..common import mask
from ..common.files.paths import shown
from ..common.files.telegram import POST, albums
from ..common.protocol import VpcError
from .config import testing
from .dispatch import failure
from .env import in_thread, run

OVER = "Stopped: it is not allowed any more."
UNREAD = "What is gone, empty or not readable cannot be sent."
WAIT = POST + 60                        # seconds for one message
HANDED_ON = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "PATH", "XDG_RUNTIME_DIR")


def program(ctx) -> tuple[list[str], dict]:
    """The bot's program and its environment. The token is read now, from the bot's own .env, and kept nowhere."""
    file = (ctx.config.get("bot") or {}).get("env")
    found = chatfiles.settings(Path(file)) if file else {}
    given = {key: found.get(key, "") for key in ("TELEGRAM_BOT_TOKEN", "ALLOWED_USER_IDS")}
    if not all(given.values()):
        raise VpcError("not_supported", f"There is no bot on {ctx.pc} that could send them.")
    if testing() and ctx.config.get("bot_api"):
        given["TELEGRAM_API"] = ctx.config["bot_api"]
    own = {key: os.environ[key] for key in HANDED_ON if key in os.environ}
    path = Path(chatfiles.__file__).with_name("agent.py")
    return [sys.executable, "-E", "-s", "-B", str(path)], own | given | {"PC_NAME": ctx.pc}


async def message(ctx, group: list[str], chat) -> dict:
    """The answer of the bot's program for one message with files."""
    argv, env = program(ctx)
    request = json.dumps({"op": "send_files", "args": {"paths": group, "chat": chat}})
    try:
        _, out, err = await run(argv, request, WAIT, env)
    except VpcError as error:
        if error.code != "timeout":
            raise
        raise VpcError("timeout", f"Telegram did not take them within {WAIT // 60} minutes.") from None
    try:
        answer = json.loads(out.splitlines()[-1])
    except (IndexError, ValueError):                    # it did not even start: its last line says why
        last = (err.strip().splitlines() or ["not a word"])[-1].replace(env["TELEGRAM_BOT_TOKEN"], "…")
        ctx.app.log.error("the program of the bot gave no answer: %s", last[:300])
        answer = {"error": "The program of the bot gave no answer."}
    if "ok" not in answer:
        raise VpcError("failed", str(answer.get("error"))[:300])
    return answer["ok"]


async def while_allowed(still, work) -> dict:
    """The result of `work`, which is ended as soon as it is not allowed any more, or nobody can say so. What has gone
    through by then counts as sent."""
    task = asyncio.ensure_future(work)
    try:
        while not (await asyncio.wait({task}, timeout=1))[0]:
            try:
                if not await still():
                    raise VpcError("locked", OVER)
            except VpcError:
                if not task.done():
                    raise
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.wait({task})


def _name(path: str) -> str:
    return shown(os.path.basename(path))


def names(listed: list[str], most: int = 10) -> str:
    """For one sentence: there may be fifty, each of 255 bytes, and what follows them has to be read too."""
    more = len(listed) - most
    first = ", ".join(name if len(name) <= 60 else f"{name[:59]}…" for name in listed[:most])
    return f"{first} and {more} more" if more > 0 else first


def _apart(group: list[str]) -> list[list[str]]:
    """The program answers with names alone. So no two files of one name go in the same message: when only one of them
    went, nobody could tell which, and the next try would send it again."""
    named: dict[str, list[str]] = {}
    for path in group:
        named.setdefault(_name(path), []).append(path)
    return [[path for path in row if path] for row in zip_longest(*named.values())]


async def post(ctx, paths: list[str], still, chat=None, tell=lambda done: None) -> dict:
    """still: async () -> whether it is allowed. `left`: the paths of those that did not go, for another try."""
    found, large, failed = await in_thread(albums, paths)
    groups = [part for group in found for part in _apart(group)]
    going = [path for group in groups for path in group]
    out = {"sent": 0, "too_large": large, "failed": failed, "why": "",
           "left": [path for path in paths if path not in going and _name(path) not in large]}
    for start in range(0, len(going), 5):       # an audit line holds five entries, and every path has to be in one
        some = {"items": going[start:start + 5]}
        await ctx.root.log("use", {"act": "files.to_chat", "args": mask.args("files.to_chat", some)})
    over = False
    for group in groups:
        answer = {"sent": 0, "failed": [_name(path) for path in group], "why": OVER}
        try:
            over = over or not await still()
            if not over:
                answer = await while_allowed(still, message(ctx, group, chat))
        except Exception as error:              # also one that nobody foresaw: what went before it is still said
            known = failure(error, ctx.pc, "a message with files")
            over, answer["why"] = known.code == "locked", known.msg
        out["sent"] += answer["sent"]
        out["too_large"] += answer.get("too_large", [])     # one that has grown since the look above
        out["failed"] += answer["failed"]
        out["why"] = answer["why"] or out["why"]
        out["left"] += [path for path in group if {_name(path), f"{_name(path)} (empty)"} & set(answer["failed"])]
        tell(out["sent"])
    if out["failed"] and not out["why"]:
        out["why"] = UNREAD
    return out
