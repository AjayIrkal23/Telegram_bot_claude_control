"""Notifications on this device (contracts 19.3): the verbs push.*, the agent's `read push`, and core.push."""
from vpc.common.protocol import VpcError, b64u

from ..push.pusher import Push


def setup(core) -> None:
    core.push = Push(core)


def _push(rctx) -> Push:
    if not isinstance(rctx.core.push, Push):                    # setup failed; the journal says why
        raise VpcError("not_supported", f"{rctx.config.pc} cannot send notifications now.")
    return rctx.core.push


async def _get(rctx, args, secret):
    push = _push(rctx)
    return {**push.subs.state(rctx.device), "key": b64u(push.sender.key.public)}


async def _set(rctx, args, secret):
    push = _push(rctx)
    push.subs.choose(rctx.device, args["kinds"], args.get("quiet"), secret)
    if secret:
        push.renewed(rctx.device)
    return await _get(rctx, args, secret)


async def _off(rctx, args, secret):
    _push(rctx).subs.off(rctx.device)
    return True


async def _test(rctx, args, secret):
    await _push(rctx).test(rctx.device)
    return True


async def _wanted(rctx):
    return {"wanted": _push(rctx).subs.wanted()}


VERBS = {"push.get": _get, "push.set": _set, "push.off": _off, "push.test": _test}
READS = {"push": _wanted}
