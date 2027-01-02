"""`display.apply` with its way back."""
import os
from pathlib import Path

from ..context import VpcError
from . import displays, layout, monitorsxml

WAIT = 60
NOBODY = "Nobody is logged in at {pc}."


async def _state(ctx, env: dict):
    data = await displays.state(ctx, env)
    if data is None:
        raise VpcError("not_supported", NOBODY.format(pc=ctx.pc))
    return data


async def _put(ctx, env: dict, wanted: list) -> None:
    """With the serial of this moment; a monitor that was unplugged is left out."""
    data = await _state(ctx, env)
    left = layout.fitted(data, wanted)
    if not left:
        return                                  # nothing of it is plugged in; Mutter has laid out what is
    try:
        await displays.configure(ctx, env, data[0], displays.TEMPORARY, left)
    except VpcError:
        if len(left) == len(wanted):
            raise
        await displays.configure(ctx, env, data[0], displays.TEMPORARY, layout.joined(data, left))


async def restore(ctx, saved: dict) -> None:
    await _put(ctx, await ctx.env(), saved["layout"])


async def apply(ctx, args: dict) -> dict:
    env = await ctx.env()
    data = await _state(ctx, env)
    wanted = layout.parse(data, args["layout"])
    try:
        await displays.configure(ctx, env, data[0], displays.VERIFY, wanted)
    except VpcError as error:
        raise VpcError("bad_args", error.msg) from None

    async def save():
        return {"layout": displays.current(await _state(ctx, await ctx.env()))}

    async def put():
        await _put(ctx, await ctx.env(), wanted)

    async def keep():
        now = await ctx.env()
        later = await _state(ctx, now)
        if displays.modes(later).keys() != displays.modes(data).keys():
            raise VpcError("failed", "A monitor was plugged in or unplugged meanwhile, so the layout was not saved "
                                     "for the next login.")
        monitorsxml.write(str(_config(now)), later, wanted)
    return {"change": await ctx.guard("rev-a", "Display settings", WAIT, save, put, restore, keep)}


def _config(env: dict) -> Path:
    return Path(env.get("XDG_CONFIG_HOME") or Path(env.get("HOME") or os.path.expanduser("~"), ".config"))
