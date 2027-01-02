"""One row's case (contracts 30.6): what it does, how the system itself proves it, and how it is put back. Below it
stand the few things that every case does: ask the machine, wait for a state, keep evidence and write to the bot."""
import asyncio
import json
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path


class Held(Exception):
    """A step that needs the owner's word: the row gets no result, and the reason is said."""


@dataclass
class World:
    m: object                                   # Machine
    s: object                                   # Standins
    d: object                                   # Device: connected and unlocked
    out: Path                                   # the folder of this cell's evidence
    m2: object = None                           # with needs="two"
    d2: object = None
    cache: dict = field(default_factory=dict)   # for as long as this machine lives


@dataclass(frozen=True)
class Case:
    do: Callable[[World], Awaitable[object]]
    proof: Callable[[World, object], Awaitable[None]]   # asserts with another tool than the app, writes into .out
    undo: Callable[[World], Awaitable[None]] | None = None
    not_here: dict[str, str] = field(default_factory=dict)   # "server" | "x11" | "wayland" | "22.04" … | "all" -> why
    breaks: bool = False                        # the next case starts from the snapshot
    needs: str = "tree"                         # tree | deb | nothing | two
    soak: bool = False                          # over 10 minutes: only with `run.py --soak`
    limit: float = 0                            # seconds, for a case of several setups that the usual ones cut off

    def reason(self, column: str) -> str | None:
        """Why this case does not run in this column, or None when it does."""
        ubuntu, _, kind = column.partition("-")
        for key in (column, kind, ubuntu, "all"):
            if key and key in self.not_here:
                return self.not_here[key]
        return None


PATIENCE = 1.0      # of every wait; the test of the cases themselves sets 0


async def sh(m, command: str, user: str = "root", timeout: float = 120) -> str:
    """What the command wrote; one that fails is a failed case."""
    rc, out, error = await m.run(command, user=user, timeout=timeout)
    assert rc == 0, f"{command.splitlines()[0][:90]} ({user}) ended with {rc}: {(out + error).strip()[-500:]}"
    return out


async def until(what: str, probe, seconds: float = 60, pause: float = 2):
    """The first true answer of `probe()`."""
    end = time.monotonic() + seconds * PATIENCE
    while True:
        found = await probe()
        if found:
            return found
        assert time.monotonic() < end, f"{what}: not within {seconds:.0f} s"
        await asyncio.sleep(pause)


async def pause(seconds: float) -> None:
    await asyncio.sleep(seconds * PATIENCE)


async def again(world, seconds: float = 120, unlock: bool = True) -> None:
    """His phone, connected anew (and unlocked): the PC had been off, or what it talked to was."""
    d = world.d
    await d.__aexit__(None, None, None)
    await d.__aenter__()
    d.seen.clear()                                  # nothing of the connection of before counts

    async def back():
        try:
            await d.connect()
            await d.auth()
            if unlock:
                await d.unlock(world.s.who["pin"])
        except Exception:                           # noqa: BLE001 - not there yet, however it says so
            return False
        return True
    await until("his phone is back", back, seconds, 3)


def keep(world, name: str, value) -> None:
    (world.out / name).write_text(value if isinstance(value, str) else json.dumps(value, indent=1, default=str))


def says(found: str, pattern: str) -> None:
    assert re.search(pattern, found), f"{pattern!r} is not what the system says:\n{found[-600:]}"


def alone(do, proof, **more) -> Case:
    """A case of the setup on a fresh machine of its own, which it leaves spoiled."""
    return Case(do, proof, needs="deb", breaks=True, **more)


def pages(told, since: int = 0) -> list[dict]:
    """What the bot has drawn in the chat since the call number `since`."""
    return [args for _, method, args in told.asked[since:] if method in ("sendmessage", "editmessagetext")]


def buttons(page: dict) -> dict[str, str]:
    """label -> data of the buttons under a page."""
    markup = page.get("reply_markup") or {}
    markup = json.loads(markup) if isinstance(markup, str) else markup
    return {one["text"]: one.get("callback_data", "") for row in markup.get("inline_keyboard", []) for one in row}


async def chat(world, text: str, *needles: str, seconds: float = 40) -> dict:
    """His message to the bot, and the page that answers it."""
    told = world.s.telegram
    since = len(told.asked)
    told.say(text, world.s.who["owner"])
    return await drawn(world, since, *needles, what=text, seconds=seconds)


async def drawn(world, since: int, *needles: str, what: str, seconds: float = 40) -> dict:
    async def page():
        found = pages(world.s.telegram, since)
        return next((one for one in found if all(needle in one.get("text", "") for needle in needles)), None)
    return await until(f"a page with {needles} after {what!r}", page, seconds, 1)
