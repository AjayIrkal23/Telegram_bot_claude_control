"""The clipboard, only when he asks for it. On Wayland through our extension; on X11 through a helper that has to stay,
because there is no clipboard manager that would keep its text."""
import asyncio
import json
import weakref

from .. import env as programs
from ..context import VpcError
from . import gs, windows

_owners: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()      # app -> the helper that owns the selection
_turns: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()       # app -> the lock of its copies
HELD = "clipboard.py"


async def get(ctx, args: dict) -> dict:
    env = await ctx.env()
    if await windows.backend(ctx, env) == "extension":
        return {"text": await windows.ask_extension(ctx, env, "GetClipboard") or ""}
    return await gs.helper(ctx, HELD, {}, env)


async def _hold(ctx, env: dict, text: str) -> None:
    proc = await programs.start([*gs.PYTHON, str(gs.HELPERS / HELD), "hold"], env, stdin=asyncio.subprocess.PIPE,
                                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        proc.stdin.write(json.dumps({"text": text}).encode() + b"\n")
        await proc.stdin.drain()
        said = await asyncio.wait_for(proc.stdout.readline(), 10)
    except (OSError, asyncio.TimeoutError):
        said = b""
    except BaseException:                       # the page went away: nobody would ever end it
        await programs.end(proc)
        raise
    if said.strip() != b"ok":
        await programs.end(proc)
        raise VpcError("failed", "The clipboard did not take it.")
    old, _owners[ctx.app] = _owners.get(ctx.app), proc
    if old is not None and old.returncode is None:
        await programs.end(old)


async def set_(ctx, args: dict) -> None:
    env = await ctx.env()
    if await windows.backend(ctx, env) == "extension":
        await windows.ask_extension(ctx, env, "SetClipboard", args["text"])
    else:                                       # in turn: one that loses it at once could not say that it had it
        async with _turns.setdefault(ctx.app, asyncio.Lock()):
            await _hold(ctx, env, args["text"])


async def teardown(app) -> None:
    owner = _owners.pop(app, None)
    if owner is not None and owner.returncode is None:
        await programs.end(owner)
