"""Signed actions (contracts 6.2, 8). vpc-root decides; the agent passes them on unchanged and does with the answer what
the answer says."""
import asyncio
import os

from ..common import registry
from ..common.protocol import VpcError
from .context import Ctx
from .outbox import parse
from .relock import PAIRS
from .rootterm import ATTACH

LIMIT = 150                             # seconds: longer than anything vpc-root runs while the app waits


class Signed:
    def __init__(self, app):
        self.app = app

    async def act(self, session, body, sig):
        if not isinstance(body, str) or not isinstance(sig, str):
            raise VpcError("bad_args", "A signed action has a body and a signature.")
        act, args = self._read(body)
        if registry.load().get(act, {}).get("guard") in ("rev", "timed") and self.app.changes.own:
            raise VpcError("busy", "Another change is still waiting for Keep.")
        # nothing is awaited before this line: vpc-root wants the actions of a browser in their order
        answer = self.app.root.send("act", sid=session.sid, body=body, sig=sig, opened_at=session.opened_at)
        try:
            data = await asyncio.wait_for(answer, LIMIT)
        except asyncio.TimeoutError:
            raise VpcError("timeout", f"{self.app.pc} took too long for this.") from None
        data = data if isinstance(data, dict) else {}
        if "allow" in data:
            return await self._allowed(session, data["allow"])
        if "change" in data:
            return {"change": data["change"]}
        return self._result(Ctx(self.app, session, act), args, data.get("result"))

    @staticmethod
    def _read(body: str) -> tuple[str, dict]:
        """Only to know what the answer will be about. What may run, vpc-root reads from the signed text itself."""
        message = parse(body) or {}
        try:
            return str(message.get("act")), registry.validate(str(message.get("act")), message.get("args"))
        except ValueError:
            return "", {}

    async def _allowed(self, session, allow: dict):
        """A `D` action of the agent: exactly what vpc-root has allowed. It has written the audit line itself."""
        ctx = Ctx(self.app, session, allow["act"])
        entry = registry.load().get(ctx.act)
        if entry is None or entry["by"] != "A":
            raise VpcError("failed", "vpc-root allowed something that is not the agent's.")
        if ctx.act in PAIRS:
            return await self.app.relock.unlock(ctx, allow.get("args"))
        return await self.app.dispatch.run(ctx, allow.get("args"), line=False)

    def _result(self, ctx: Ctx, args: dict, result):
        """What vpc-root gives out under a token of its own goes to the browser under one of the agent."""
        if ctx.act == "term.root.attach":
            return {"ticket": ctx.ticket("term", {ATTACH: result["attach"], **args})}
        if ctx.act == "rfiles.download":
            name = result.get("name") or _name(args["items"])
            return self.app.transfers.download_as_root(ctx, name, result["token"], args["items"]) | {"name": name}
        if ctx.act == "rfiles.upload":
            return self.app.transfers.upload_as_root(ctx, result["token"], args) | {"offset": result.get("offset", 0)}
        return result


def _name(items: list[str]) -> str:
    """The name of the download, when vpc-root does not say it."""
    if len(items) > 1:
        return "files.zip"
    return os.fsencode(os.path.basename(items[0].rstrip("/")) or "files").decode("utf-8", "replace")
