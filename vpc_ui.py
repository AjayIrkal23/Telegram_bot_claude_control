"""The pages of Docketrun Assist in the panel (ui-chat.md 3). The buttons under the messages of vpc-root are in vpc_tap.py.

What changes a PC is asked first, and the button that does it works once, for 60 s (marks.py): a PC that takes over may answer taps that
have waited. Nothing here opens anything: it looks, or takes access away."""
from __future__ import annotations

import asyncio
from contextlib import suppress

from telegram.error import TelegramError

import assist
import pccall
import peerway
import views
import vpc_plain
import vpc_views
from lockall import lock_all
from marks import MARKS
from panel import Screen, finish, soon
from pcs import PCS, Entry, Offline
from tasks import once
from vpc_calls import ASK, WAIT, ask, do
from vpc_tap import on_vpc_button  # noqa: F401 - bot.py registers it

SPEED_WAIT = 90
TESTING: dict[str, asyncio.Future] = {}     # the speed tests that run, by PC: a second tap joins


async def _agreed(screen: Screen, mark: str, bound: tuple, now, again) -> bool:
    """Whether the tap after a question counts. A second one says so and shows the page as it is, an old one asks again."""
    said = MARKS.take(mark, *bound)
    if said == "ok":
        return True
    if said == "used":
        await screen.toast("Done already.")
        await now()
    else:
        await screen.toast("That question is old. Here it is again.", alert=True)
        await again()
    return False


async def status(screen: Screen, pc: Entry) -> None:
    if await soon(screen, pccall.call(pc, "app_page", ASK), views.waiting(pc.name, "Status")) is None:
        info = await soon(screen, pccall.call(pc, "info", ASK), views.waiting(pc.name, "Status"))
        return await screen.show(vpc_plain.status(pc.name, info))
    if (got := await ask(screen, pc, "status")) is not None:
        await screen.show(vpc_views.status(pc.name, got))


async def speed(screen: Screen, pc: Entry) -> None:
    if not PCS.me.shared:
        return await _test(screen, pc)
    if (got := await ask(screen, pc, "status")) is not None:
        last = got.get("speed") or {}
        used = round(((last.get("bytes_down") or 0) + (last.get("bytes_up") or 0)) / 1e6)
        await screen.show(vpc_views.ask_speed(pc.name, used, MARKS.new("vr", pc.name)))


async def speed_now(screen: Screen, pc: Entry, mark: str) -> None:
    async def now() -> None:
        running = TESTING.get(pc.name)
        await (_test(screen, pc) if running and not running.done() else status(screen, pc))

    if await _agreed(screen, mark, ("vr", pc.name), now, lambda: speed(screen, pc)):
        await _test(screen, pc)


async def _test(screen: Screen, pc: Entry) -> None:
    call, first = once(TESTING, pc.name, lambda: pccall.call(pc, "vpc", SPEED_WAIT, cmd="speed"))
    if not first:
        await screen.toast("A test is running already.")
    with suppress(TelegramError):       # a picture of the progress is not worth losing the result
        await screen.show(vpc_views.testing(pc.name))
    try:
        page = vpc_views.speed_result(pc.name, await asyncio.shield(call))
    except (Offline, RuntimeError) as e:
        page = vpc_views.failed(pc.name, str(e), f"vq:{views.tag(pc.name)}", "Speed test")
    if screen.current or (first and screen.panel.view != screen.view):
        await finish(screen, page, bad=True, wait=False)


async def devices(screen: Screen, pc: Entry, page: str = "0") -> None:
    if (got := await ask(screen, pc, "devices")) is None:
        return
    mine = await assist.page_of(pc)
    # the buttons of the chat can lead to the page that lists all PCs: then this PC's own page is offered too
    other = mine and mine["up"] and await assist.front(mine) != mine["host"]
    await screen.show(vpc_views.devices(pc.name, got, f"https://{mine['host']}/tg/" if other else None, int(page)))


async def ask_remove(screen: Screen, pc: Entry, device: str) -> None:
    if (got := await ask(screen, pc, "devices")) is None:
        return
    found = next((d for d in got["rows"] if d["id"] == device), None)
    if found is None:
        await screen.toast("That device is not paired any more.", alert=True)
        return await devices(screen, pc)
    name = vpc_views.apart(found, got["rows"])
    await screen.show(vpc_views.ask_remove(pc.name, found, MARKS.new("vy", pc.name, device), name))


async def remove(screen: Screen, pc: Entry, device: str, mark: str) -> None:
    if not await _agreed(screen, mark, ("vy", pc.name, device), lambda: devices(screen, pc), lambda: ask_remove(screen, pc, device)):
        return
    if await do(screen, pc, "Remove it", "remove", device=device):
        await screen.toast("Removed.")
        await devices(screen, pc)


async def ask_browsers(screen: Screen, pc: Entry) -> None:
    await screen.show(vpc_views.ask_browsers(pc.name, MARKS.new("vbd", pc.name)))


async def remove_browsers(screen: Screen, pc: Entry, mark: str) -> None:
    if not await _agreed(screen, mark, ("vbd", pc.name), lambda: devices(screen, pc), lambda: ask_browsers(screen, pc)):
        return
    if await do(screen, pc, "Remove them", "remove_browsers"):
        await screen.toast("All browsers removed.")
        await devices(screen, pc)


async def ask_door(screen: Screen, pc: Entry) -> None:
    await screen.show(vpc_views.ask_door(pc.name, MARKS.new("vcd", pc.name)))


async def close_door(screen: Screen, pc: Entry, mark: str) -> None:
    if not await _agreed(screen, mark, ("vcd", pc.name), lambda: devices(screen, pc), lambda: ask_door(screen, pc)):
        return
    if await do(screen, pc, "Close it", "close_door"):
        await screen.toast("Closed for every browser. Open it again in the app.", alert=True)
        await devices(screen, pc)


async def ask_lock(screen: Screen, pc: Entry) -> None:
    await screen.show(vpc_views.ask_lock(pc.name, len(PCS.all), MARKS.new("vk", pc.name)))


async def lock(screen: Screen, pc: Entry, mark: str) -> None:
    if await _agreed(screen, mark, ("vk", pc.name), lambda: status(screen, pc), lambda: ask_lock(screen, pc)):
        await lock_now(screen, pc)


async def lock_now(screen: Screen, pc: Entry) -> None:
    """Locks every PC and says who was locked: the confirmed button, and /lock."""
    locking = asyncio.ensure_future(lock_all(screen.bot))     # before the page: a chat that takes nothing must not keep the PCs open
    with suppress(TelegramError):
        await screen.show(vpc_views.locking(pc.name))
    done, unsure, missed, other_bot, trouble = await locking
    page = vpc_views.locked(pc.name, done, unsure, missed, other_bot, trouble, MARKS.new("vk", pc.name))
    await finish(screen, page, bad=bool(unsure or missed or other_bot or trouble), wait=False)


async def _takes_over(pc: Entry) -> str | None:
    """Another PC, whose own page the buttons lead to when the page of `pc` goes, which they lead to now."""
    mine = await assist.page_of(pc)
    if not mine or await assist.front(mine) != mine["host"]:
        return None
    for another in PCS.all:
        if another.name != pc.name and (there := await assist.page_of(another)) and there["up"]:
            return another.name
    return None


async def ask_off(screen: Screen, pc: Entry) -> None:
    other = await soon(screen, _takes_over(pc), views.waiting(pc.name, "Status"))
    await screen.show(vpc_views.ask_off(pc.name, other, MARKS.new("vz", pc.name)))


async def turn_off(screen: Screen, pc: Entry, mark: str) -> None:
    if not await _agreed(screen, mark, ("vz", pc.name), lambda: status(screen, pc), lambda: ask_off(screen, pc)):
        return
    if await do(screen, pc, "Turn it off", "off"):
        await screen.show(vpc_views.off_done(pc.name))


async def overview(screen: Screen) -> None:
    """/status: the block of this PC, the card of each other one that the peer link reaches."""
    async def one(pc: Entry, row: dict | None) -> tuple:
        try:
            if pc.name == PCS.me.name:
                if await pccall.call(pc, "app_page", ASK) is None:
                    return pc.name, None
                return pc.name, await pccall.call(pc, "vpc", WAIT, cmd="status")
            if not (pc.host or (row or {}).get("host")):      # no address: no app there
                return pc.name, None
            card = await peerway.card(pc) if row and row.get("online") else None
            return pc.name, peerway.figures(card) or False
        except Exception as e:  # noqa: BLE001 - the block of that PC says it
            return pc.name, str(e) or type(e).__name__

    async def all_of_them() -> list:
        rows = {r.get("name"): r for r in await peerway.rows()}
        return await asyncio.gather(*(one(e, rows.get(e.name)) for e in PCS.all))

    await screen.show(vpc_views.overview(await soon(screen, all_of_them(), vpc_views.overview_waiting())))
