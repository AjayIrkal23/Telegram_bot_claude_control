"""Joining, taking off and the bot's token from the app (contracts 27.6): the verbs of vpc-root. The invitation goes
back sealed; a token only comes in sealed."""
from vpc.common.protocol import VpcError

from .. import bottoken


def _token(secret) -> str:
    token = secret.get("token") if isinstance(secret, dict) else None
    if not isinstance(token, str) or len(token) > 100:
        raise VpcError("bad_args", "The token is missing.")
    return token


async def _invite(rctx, args, secret):
    return rctx.reply(rctx.core.invites.make(args["bot"], args["login"], rctx.device))


async def _uninvite(rctx, args, secret):
    rctx.core.invites.drop()


async def _forget(rctx, args, secret):
    rctx.core.peers.forget(args["host"], "taken off in the app")


async def _alone(rctx, args, secret):
    rctx.core.peers.alone(args["host"], args["yes"])


async def _check(rctx, args, secret):
    return await bottoken.check(rctx.core, _token(secret))


async def _set(rctx, args, secret):
    return await bottoken.put(rctx.core, _token(secret), bool(args.get("take")))


VERBS = {"vpc.pc.invite": _invite, "vpc.pc.uninvite": _uninvite, "vpc.pc.forget": _forget, "vpc.pc.alone": _alone,
         "vpc.bot.check": _check, "vpc.bot.set": _set}
