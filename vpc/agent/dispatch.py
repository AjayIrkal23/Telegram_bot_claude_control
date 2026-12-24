"""Runs one action of the registry for a browser, the chat or the core itself: is it known, may he, are the arguments
right, can this PC do it. Then the area's handler, and the audit line."""
import asyncio
import json
import logging
import time
from pathlib import Path

from ..common import mask, registry
from ..common.protocol import APP_NAME, VpcError
from . import env
from .context import Ctx, Topic

log = logging.getLogger("vpc.agent")
LIMIT = 120                             # seconds that one action may take; what needs longer is a job
WHY = {"desktop": "Nobody is logged in at the desktop of {pc}."}
# Only an action that leaves an audit line is use and puts the idle lock off: a page asks for the others by itself.
PASTES = ("term.paste", "clip.set")     # they leave none, but are his hand
QUEUE = "files.upload"                  # it leaves one, but the queue asks for each file when its turn comes, for hours


class Dispatch:
    def __init__(self, app):
        self.app = app
        self.caps: dict = {}
        self._asked = -1e9
        self.fixtures = Path(app.config["fixtures"]) if app.config.get("fixtures") else None

    # what this PC can do

    async def ask_caps(self) -> dict:
        self._asked = time.monotonic()
        if recorded := self._recorded("caps.json"):
            self.caps = {"desktop": True, "own": not self.app.shared} | recorded[0]
            return self.caps
        try:
            desktop = await env.desktop()
        except VpcError:
            desktop = False
        self.caps = await self.app.areas.caps(self.app.ctx) | {"desktop": desktop, "own": not self.app.shared}
        return self.caps

    async def _need(self, names) -> None:
        missing = [name for name in names if not self.caps.get(name)]
        if missing and time.monotonic() - self._asked > 5:      # somebody may have logged in since the last look
            await self.ask_caps()
            missing = [name for name in names if not self.caps.get(name)]
        if missing:
            raise VpcError("not_supported", WHY.get(missing[0], "{pc} does not have this.").format(pc=self.app.pc))

    # actions

    def level(self, act: str) -> str:
        return registry.level_for(act, self.app.shared)

    async def request(self, session, act, args):
        """A `req` of the browser. What vpc-root has to decide goes to vpc-root, signed."""
        entry = registry.load().get(act) if isinstance(act, str) else None
        if entry is None:
            raise VpcError("unknown_action", "This PC does not know that action.")
        level = self.level(act)
        if entry["by"] == "R" or level == "D":
            raise VpcError("need_signed", "This action has to be signed.")
        await session.allow(level)
        if act in PASTES or entry["log"] and act != QUEUE:
            session.used()
        return await self.run(Ctx(self.app, session, act), args)

    async def run(self, ctx: Ctx, args: dict | None, line: bool = True):
        """The action ctx.act, which somebody was allowed to run. line: leave a `use` in the audit log."""
        entry = registry.load()[ctx.act]
        try:
            ctx.args = registry.validate(ctx.act, args)
        except ValueError as error:
            raise VpcError("bad_args", str(error)) from None
        await self._need(entry["needs"])
        async with self.app.relock.turn(ctx.act):
            data = await self._call(ctx)
            self.app.relock.locked(ctx.act)
        if line and entry["log"] and not ctx.logs_later:
            await ctx.root.log("use", self.detail(ctx))
        return data

    @staticmethod
    def detail(ctx: Ctx) -> dict:
        return {"act": ctx.act, "args": mask.args(ctx.act, ctx.args)}

    async def _call(self, ctx: Ctx):
        if recorded := self._recorded(f"acts/{ctx.act}.json"):
            with open(Path(self.app.state_dir, "acts.log"), "a", encoding="utf-8") as file:
                file.write(json.dumps({"act": ctx.act, "args": ctx.args}) + "\n")
            return recorded[0]
        handler = self.app.areas.handlers.get(ctx.act)
        if handler is None:
            raise VpcError("not_supported", f"This part of {APP_NAME} does not run on {self.app.pc}.")
        try:
            return await asyncio.wait_for(handler(ctx, ctx.args), LIMIT)
        except asyncio.TimeoutError:
            raise VpcError("timeout", f"{self.app.pc} took longer than {LIMIT} s for this.") from None

    # test mode

    def _recorded(self, name: str) -> list:
        """[what the fixture holds], or [] when there is none."""
        path = self.fixtures / name if self.fixtures else None
        return [json.loads(path.read_text("utf-8"))] if path and path.exists() else []

    def topic(self, name: str):
        """The Topic or Stream that serves `name`, or None."""
        if self._recorded(f"topics/{name}.json"):
            async def read(ctx, args):
                return self._recorded(f"topics/{name}.json")[0]
            return Topic(1, read)
        return self.app.areas.topics.get(name)


def failure(error: BaseException, pc: str, what: str) -> VpcError:
    """What the browser hears of any error. The words of an unexpected one stay on the PC."""
    if isinstance(error, VpcError):
        return error
    log.error("%s failed", what, exc_info=error)
    return VpcError("failed", f"Something went wrong on {pc}. The log of vpc-agent says what.")
