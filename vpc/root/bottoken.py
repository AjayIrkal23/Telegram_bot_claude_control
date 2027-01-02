"""A new token, another bot (contracts 27.7). The token stands in two files, vpc-root's and the bot's own; both
change or neither does. The token is never written to a log, an error or the screen."""
import asyncio
import json
import os
import pwd
import re
import stat
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

from vpc.common import botmove
from vpc.common.protocol import VpcError

from . import envline, store
from .botapi import BotApi

TOKEN = re.compile(r"\d{1,20}:[A-Za-z0-9_-]{20,80}")   # Telegram is asked in any case
SERVICE = "claude-rc-bot"
ENVLINE = str(Path(__file__).with_name("envline.py"))


def _home(core) -> Path:
    if core.config.test:        # a test never reaches the settings of the one who runs it
        given = json.loads(core.config.path.read_text()).get("home")
        return Path(given) if given else core.config.state_dir / "home"
    return Path(pwd.getpwuid(core.config.uid).pw_dir)


async def _ask(core, token: str, method: str, payload: dict) -> tuple[int, dict]:
    api = BotApi(SimpleNamespace(token=token, bot_api=core.config.bot_api))
    return await asyncio.get_running_loop().run_in_executor(None, api._post, method, payload)


async def check(core, token: str) -> dict:
    """{id, username, name, webhook, same, started} of a token."""
    if not TOKEN.fullmatch(token):
        raise VpcError("bad_args", "That is no token of a bot. Copy the whole line that BotFather gave you.")
    status, me = await _ask(core, token, "getMe", {})
    if status in (401, 404):
        raise VpcError("not_found", "Telegram does not know this token.")
    hook_status, hook = await _ask(core, token, "getWebhookInfo", {}) if status == 200 else (0, {})
    if status != 200 or hook_status != 200:
        raise VpcError("failed", "Telegram did not answer. Try again.")
    try:
        number, username = int(me["result"]["id"]), str(me["result"]["username"])
        name, url = str(me["result"].get("first_name") or username), str(hook["result"].get("url") or "")
    except (KeyError, TypeError, ValueError, AttributeError):
        raise VpcError("failed", "Telegram did not answer. Try again.") from None
    # a bot may not write to somebody who never tapped Start: Telegram refuses this with 403 before that
    started, _ = await _ask(core, token, "sendChatAction", {"chat_id": core.config.owner_ids[0], "action": "typing"})
    return {"id": number, "username": username, "name": name, "webhook": (urlsplit(url).hostname or url) or None,
            "same": number in core.config.bot_ids, "started": started == 200}


async def _as_user(core, path: str, token: str) -> None:
    if os.geteuid() != 0:
        envline.put(path, token)
        return
    user = pwd.getpwuid(core.config.uid).pw_name
    code, _, _ = await core.run(["/usr/sbin/runuser", "-u", user, "--", "/usr/bin/python3", "-I", ENVLINE, path],
                                input=token, timeout=30)
    if code:
        raise OSError("not written")


async def _write_both(core, token: str) -> None:
    ours = core.config.setup / "bot.env"
    before = ours.read_bytes() if ours.exists() else b""
    try:
        envline.put(str(ours), token)
        await _as_user(core, str(_home(core) / ".config/claude-rc-bot/bot.env"), token)
    except (OSError, VpcError):                 # VpcError: the writer as the user took too long or did not start
        ours.write_bytes(before)
        raise VpcError("failed", "The new token could not be written. Nothing was changed.") from None


def _other_bot(core, number: int) -> None:
    """root.json keeps the id of the bot whose Telegram door this PC opens."""
    path = core.config.path
    data = json.loads(path.read_text("utf-8"))
    data["bot_ids"] = [number]
    store.write(path, (json.dumps(data, indent=1) + "\n").encode(), stat.S_IMODE(path.stat().st_mode))
    core.config.bot_ids = [number]


async def put(core, token: str, take: bool = False) -> dict:
    """{username, same}. The last words go out with the old token, then both files, the memory, the service."""
    found = await check(core, token)
    name, same = found["username"], found["same"]
    if found["webhook"] and not take:
        raise VpcError("refused", f"The bot @{name} sends its messages to {found['webhook']}. Take it over only "
                                  "when that service is not needed any more.")
    if not same and not found["started"]:
        raise VpcError("refused", f"Tap Start in @{name} first.")
    if found["webhook"] and (await _ask(core, token, "deleteWebhook", {}))[0] != 200:
        raise VpcError("failed", "Telegram did not answer. Try again.")
    old = core.config.token
    if not same and old:
        await botmove.leave(old, core.config.owner_ids[0], core.config.pc,
                            f"{core.config.pc} has a chat of its own now: @{name}.", core.config.bot_api)
    await _write_both(core, token)
    if not same:
        _other_bot(core, found["id"])
    core.config.token = token
    core.notices.api = BotApi(core.config)
    if core.store.state["invite"].get("bot"):
        core.invites.drop()             # it holds the token of before
    core.audit.write("bot_token", {"username": name, "same": same})
    core.peers.write(bot=name)
    await core.run(["systemctl", "restart", SERVICE], timeout=60)     # last: the change stands if this fails
    return {"username": name, "same": same}


ROOT = {"bot": (lambda core, token, take=False: put(core, token, take), {"token": "str(100)", "take": "bool?"})}
OPS: dict = {}
ADMIN: dict = {}
