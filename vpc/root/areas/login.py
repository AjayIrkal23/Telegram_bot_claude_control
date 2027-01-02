"""The web login (contracts 10.3, 25): the verbs of vpc-root, and what `sudo vpc login` and the chat do with it.
The name and the password arrive sealed, or from uid 0."""
from vpc.common.protocol import VpcError


async def _get(rctx, args, secret):
    return rctx.core.login.state()


async def _set(rctx, args, secret):
    given = secret if isinstance(secret, dict) else {}
    user, password = given.get("user"), given.get("password")
    if not isinstance(user, str) or not isinstance(password, str) or len(user) > 200 or len(password) > 600:
        raise VpcError("bad_args", "The name or the password is missing.")
    await rctx.core.login.set(user, password, rctx.sid)


async def _off(rctx, args, secret):
    rctx.core.login.off("switched off in the app", rctx.sid)


async def _control(rctx, args, secret):
    rctx.core.login.control_by(args["way"])


async def _trust(rctx, args, secret):
    rctx.core.passes.trust(args["host"], args["key"], args["on"])


async def _show(rctx, args, secret):
    rctx.core.passes.show(args["host"], args.get("root_pub"))


async def _allow(rctx, args, secret):
    """Ten minutes of the password for one unknown place of his. It never lifts `hold`."""
    return rctx.core.login.window.open()


async def set_at_pc(core, user: str, password: str) -> bool:
    """`sudo vpc login`: root at the PC, so the time of day is right too."""
    core.trust_clock()
    await core.login.set(user, password)
    core.audit.write("act", {"act": "vpc.login.set", "args": {}})
    return True


def off_at_pc(core) -> None:
    """From the chat or the PC: what takes access away never waits for the log."""
    try:
        core.login.off("switched off at the PC or in the chat")
    finally:
        core.audit.write("act", {"act": "vpc.login.off", "args": {}})


VERBS = {"vpc.login.get": _get,"vpc.login.set": _set, "vpc.login.off": _off, "vpc.login.control": _control,
         "vpc.login.trust": _trust, "vpc.login.show": _show, "vpc.login.allow": _allow}
