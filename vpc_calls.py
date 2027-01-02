"""What the chat asks of Docketrun Assist on this PC, and what becomes of an answer that does not come. The flows are in vpc_ui.py and
vpc_tap.py."""
from __future__ import annotations

import asyncio

import pccall
import views
import vpc_views
from panel import Screen, finish, soon
from pcs import Entry, Offline
from tasks import once

ASK, WAIT = 8, 30       # seconds: of something that he waits for beside others, of a page
CHANGING: dict[str, asyncio.Future] = {}    # changes on their way: the same tap twice is one, else the second would hear "not paired"


async def ask(screen: Screen, pc: Entry, cmd: str):
    """The answer of the app of `pc`. None: it gave none, and the page says why."""
    try:
        return await soon(screen, pccall.call(pc, "vpc", WAIT, cmd=cmd, args={}), views.waiting(pc.name, "Status"))
    except RuntimeError as e:
        await screen.show(vpc_views.failed(pc.name, str(e), screen.view, "Paired devices" if cmd == "devices" else "Status"))
        return None


def change(pc: Entry, cmd: str, wait: float, args: dict) -> tuple[asyncio.Future, bool]:
    """The answer to a request that changes `pc`, and whether this call has sent it."""
    call, first = once(CHANGING, f"{pc.name}:{cmd}:{args}", lambda: pccall.call(pc, "vpc", wait, cmd=cmd, args=args))
    return asyncio.shield(call), first


async def do(screen: Screen, pc: Entry, button: str, cmd: str, **args) -> bool:
    """A change that he has confirmed with `button`. That it failed he hears also when he has gone elsewhere: he takes it for done."""
    call, first = change(pc, cmd, WAIT, args)
    try:
        await soon(screen, call, views.waiting(pc.name, "Status"))
        return True
    except (Offline, RuntimeError) as e:
        page = views.offline(pc.name, screen.view) if isinstance(e, Offline) else vpc_views.failed(pc.name, str(e), screen.view)
        note = vpc_views.not_done(pc.name, button, str(e)), ()
    if screen.current or (first and screen.panel.view != screen.view):
        await finish(screen, page, bad=True, note=note, wait=False)
    return False
