"""What every root verb needs: a command that has to work, a file that is whole or untouched, steps that belong
together, and the two levels of what is protected (contracts 10.2)."""
import asyncio
import base64
from weakref import WeakKeyDictionary

from vpc.common import mask
from vpc.common.files.names import JOINERS
from vpc.common.files.paths import errors
from vpc.common.protocol import VpcError

_TURNS: WeakKeyDictionary = WeakKeyDictionary()         # vpc-root -> {subject: its lock}


def turn(rctx, subject: str) -> asyncio.Lock:
    """For looking and then changing as one step: of two devices at once, the second looks when the first is done."""
    return _TURNS.setdefault(rctx.core, {}).setdefault(subject, asyncio.Lock())


def last(text: str, default: str, line: int = -1) -> str:
    """One line for him out of what a command said: the last, or the one with the number `line`."""
    lines = [part.strip() for part in text.splitlines() if part.strip()]
    return mask.command(lines[line])[:200] if lines else default


async def out(rctx, argv: list[str], line: int = -1, said: str = "", **more) -> str:
    """The output of a command that has to end well, else `failed` with one line of what it said. said: that text
    instead, for a command that was given a secret and may repeat it."""
    rc, text, err = await rctx.run(argv, **more)
    if rc != 0:
        raise VpcError("failed", said or last(err or text, f"{argv[0]} ended with {rc}.", line))
    return text


async def write(rctx, path: str, data: bytes, mode: int = 0o644) -> None:
    """A file of the system, written beside and renamed. In test mode the path is only written down."""
    def work() -> None:
        with errors():
            rctx.core.runner.restore(path, base64.b64encode(data).decode(), mode)
    await asyncio.to_thread(work)


def may(rctx, found: tuple[str, str] | None, protected: str, args: dict) -> None:
    """found: what protect says. `refuse` holds for every action, `danger` for all but the action `protected`."""
    if not found:
        return
    level, why = found
    if level == "refuse":
        raise VpcError("refused", why)
    if rctx.act != protected:
        raise VpcError("need_danger", why, {"why": why, "act": protected, "args": args})


def strictest(found) -> tuple[str, str] | None:
    return max((f for f in found if f), key=lambda f: f[0] == "refuse", default=None)


def plain(text: str, what: str, most: int = 200) -> str:
    """A text of his for a program or a file: one line, without control characters. JOINERS hold letters of Hindi or
    Kannada and emoji together, so they stay."""
    seen = "".join(c for c in text if c not in JOINERS)
    if not seen.strip() or len(text) > most or not seen.isprintable():
        raise VpcError("bad_args", f"{what}: one line of at most {most} characters, without invisible ones.")
    return text
