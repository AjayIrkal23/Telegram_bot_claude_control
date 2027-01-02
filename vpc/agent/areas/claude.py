"""Claude and GitHub on the page Claude (contracts 21): projects, sessions, and the two logins. The work stands in
vpc/agent/claude, and behind it in the bot's own program."""
import asyncio
import shutil
import weakref

import sessions  # the bot's own module: a login shell, as Claude itself is started

from ...common.protocol import VpcError
from ..claude import logins, running
from ..claude.bot import PROGRAM
from ..context import Topic
from ..env import run

WAIT = 2                                # seconds that a browser waits for the answer; the core gives up after 3
_looks: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()                 # app -> the last look for the program `claude`


async def _installed() -> bool:
    """Whether his login shell finds the program. An alias alone would not count."""
    try:
        line = sessions.in_login_shell(["sh", "-c", "command -v claude"])
        return (await run(line, timeout=20, env={"PATH": "/usr/bin:/bin"}))[0] == 0
    except (VpcError, OSError):                                    # no answer is no "yes", and the next look asks again
        return False


async def caps(ctx) -> dict:
    """Asked at every login of a browser. A shell with many settings may take seconds, so what was found once holds, and while
    nobody knows yet the page is there: a start that fails says why."""
    if not (ctx.config.get("bot") and PROGRAM.is_file() and shutil.which("tmux")):
        return {"claude": False}
    look = _looks.get(ctx.app)
    if look is None or (look.done() and (look.cancelled() or not look.result())):
        look = _looks[ctx.app] = ctx.app.spawn(_installed())
    done, _ = await asyncio.wait({look}, timeout=WAIT)
    return {"claude": look.result() if done else True}


async def setup(app) -> None:
    await caps(app.ctx)


HANDLERS = {
    "claude.projects": running.projects, "claude.project": running.project, "claude.open": running.open_,
    "claude.stop": running.stop, "claude.clear": running.clear, "claude.stop_older": running.stop_older,
    "claude.account": logins.who, "claude.login": logins.login, "claude.login_code": logins.login_code,
    "github.login": logins.github_login, "github.result": logins.github_result,
}
TOPICS = {"claude": Topic(5, running.read_all), "claude_session": Topic(3, running.read_one)}
