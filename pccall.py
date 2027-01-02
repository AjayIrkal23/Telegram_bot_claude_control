"""What a page asks of the PC that it is about, and which PCs the bot has."""
import asyncio

import assist
import pcs
from pcs import Offline

MORE = 2    # seconds on top of what the action allows itself, so that its own reason comes first


def listed() -> list:
    return list(pcs.PCS.all)


async def call(pc, op: str, wait: float = 20, **args):
    """agent.OPS[op] for a page about `pc`. A page about another PC than this one is not answered here (contracts 26)."""
    if pc.name != assist.here().name:
        raise Offline(pc.name)
    try:
        return await asyncio.wait_for(pcs.call(op, **args), wait + MORE)
    except asyncio.TimeoutError:
        raise Offline(pc.name) from None
