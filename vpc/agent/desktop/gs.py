"""The agent's side of the gi helpers: one JSON question to a program under /usr/bin/python3, one JSON answer. The
desktop's environment is read for each call, so a new login is seen at once. Nothing is cached: what the app shows is
what holds at this moment."""
import json
from pathlib import Path

from ..context import VpcError

PYTHON = ["/usr/bin/python3", "-I", "-B"]
HELPERS = Path(__file__).resolve().parents[1] / "helpers"
TIMEOUT = 20


async def helper(ctx, program: str, request: dict, env: dict | None = None):
    env = env or await ctx.env()
    rc, out, err = await ctx.run([*PYTHON, str(HELPERS / program)], stdin=json.dumps(request), timeout=TIMEOUT, env=env)
    try:
        if rc != 0:
            raise ValueError
        return json.loads(out)
    except ValueError:
        line = err.strip().splitlines()[-1][:200] if err.strip() else ""
        raise VpcError("failed", line or f"{program} did not answer.") from None


async def batch(ctx, ops: list, env: dict | None = None) -> list:
    """The results of the operations, in their order; each says itself whether it worked."""
    if not ops:
        return []
    return (await helper(ctx, "gsettings.py", {"ops": ops}, env))["results"]


def op(what: str, one: tuple, **more) -> dict:
    """One operation on a (schema, key, path) of a row."""
    schema, name, path = one
    return {"op": what, "schema": schema, "key": name, **({"path": path} if path else {}), **more}
