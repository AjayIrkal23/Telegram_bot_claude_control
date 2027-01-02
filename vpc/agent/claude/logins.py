"""The two logins of this PC: Claude by a sign-in page and the code that it shows, GitHub by a one-time code.

The old login stays until the new one works, because the bot never logs out: `claude auth login` replaces it only when the code
was right, and `gh auth logout` would end the login of every PC that has the same token.

Nothing of a login is written down: its link goes straight into the answer, never into a job; the code of the page comes as
`text`, which the audit log leaves out, and leaves here only through the stdin of the bot's program."""
import asyncio
import hashlib
import re
import weakref

import account  # the bot's own module: the forms of an address and of a code, and what tells two logins apart

from ..context import VpcError
from .bot import call

GITHUB = "https://github.com/login/device"
ONE_TIME = re.compile(r"[A-Z0-9]{4}-[A-Z0-9]{4}")


class _Begun:
    """The Claude login that a device has begun last, and how its code ended: a phone may lose the network before it hears that,
    and then it sends the same code again, to a login that is over."""

    def __init__(self, state: str | None = None):
        self.state = state                      # for account.outdated
        self.turn = asyncio.Lock()              # the same code again waits for the first
        self.sent, self.answer = b"", None      # a hash of the code, never the code


# app -> {device: _Begun}. By the device and not by the page: it holds over a reload, and a phone that was at the sign-in page
# comes back with a new connection.
_begun: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


async def who(ctx, args):
    claude, github = await asyncio.gather(call(ctx, "whoami"), call(ctx, "github"))
    return {"claude": None if claude == account.LOGGED_OUT else claude, "github": github}


# Claude

async def login(ctx, args):
    email = args["email"].strip()
    if not account.EMAIL_RE.fullmatch(email):
        raise VpcError("bad_args", "That is not an email address.")
    found = await call(ctx, "login", 50, email=email)
    if not found["url"]:
        raise VpcError("failed", "Claude gave no sign-in page.", {"screen": found["screen"]})
    _begun.setdefault(ctx.app, {})[ctx.device] = _Begun(account.state_of(found["url"]))
    return {"url": found["url"]}


async def login_code(ctx, args):
    code = args["text"].strip()
    if not account.CODE_RE.fullmatch(code):
        raise VpcError("bad_args", "That is not the code from the page.")
    mine, mark = _begun.setdefault(ctx.app, {}).setdefault(ctx.device, _Begun()), hashlib.sha256(code.encode()).digest()
    async with mine.turn:
        if mine.sent == mark:
            return mine.answer
        answer = await _submit(ctx, code, mine.state)
        if answer["result"] in ("ok", "failed"):        # its end; the other two may be something else a moment later
            mine.sent, mine.answer = mark, answer
        return answer


async def _submit(ctx, code: str, seen: str | None) -> dict:
    try:
        found = await call(ctx, "login_code", 50, code=code, seen=seen)
    except VpcError as error:
        raise VpcError(error.code, account.without(error.msg, code) or "Claude did not take the code.") from None
    return {"result": found["result"], "screen": account.without(found["screen"], code), "at": found["at"],
            "running": len(found["running"])}


# GitHub

async def github_login(ctx, args):
    found = await call(ctx, "github_login", 50)
    if not found["code"]:
        raise VpcError("failed", "GitHub gave no code.", {"screen": found["screen"]})
    return {"code": found["code"], "url": GITHUB}


async def github_result(ctx, args):
    """Waits up to 25 s, so the page asks again until the code has run out."""
    if not ONE_TIME.fullmatch(args["code"]):
        raise VpcError("bad_args", "That is not a code of GitHub.")
    return await call(ctx, "github_result", 45, code=args["code"])
