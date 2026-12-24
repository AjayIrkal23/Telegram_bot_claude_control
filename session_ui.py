"""Claude sessions in the chat: starting or resuming one live in the panel, the running ones, their output and stopping."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from contextlib import suppress

from telegram.error import TelegramError

import session_views
import views
from agent import URL_WAIT, mark
from panel import Screen, notify, soon
from pcs import Pc

log = logging.getLogger("claude-rc-bot")
TICK = 4                 # seconds between the updates of "◐ Starting…"
READY_NOTE = 600         # seconds after which the message "… is ready" removes itself
OPENING: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)  # one open at a time per folder
# what is being started or stopped: the same tap again waits for it instead of doing it twice
STARTING: dict[str, asyncio.Future] = {}
STOPPING: dict[str, asyncio.Future] = {}


def _once(running: dict, what: str, job) -> tuple[asyncio.Future, bool]:
    """The future of `job()` under the name `what`, and whether this call has started it."""
    if what in running:
        return running[what], False
    running[what] = asyncio.ensure_future(job())
    running[what].add_done_callback(lambda _: running.pop(what, None))
    return running[what], True


async def start(screen: Screen, pc: Pc, found: dict, chat: dict | None = None) -> None:
    """Starts claude in the folder `found`, or resumes `chat` there. The panel shows it; if he has moved on, a message."""
    label, path = found["label"], found["path"]
    doing = f"Resuming “{views.cut(chat['title'], 50)}”" if chat else "Starting Claude"

    async def open_it() -> dict:
        async with OPENING[f"{pc.name}:{path}"]:  # another chat of this folder waits, then finds the session running
            return await pc.call("open_chat", 90, path=path, chat=chat and chat["id"])

    await screen.show(session_views.starting(pc.name, label, doing))
    call, first = _once(STARTING, f"{pc.name}:{path}:{chat and chat['id']}", open_it)
    began = time.monotonic()
    while not (await asyncio.wait({call}, timeout=TICK))[0]:
        with suppress(TelegramError):  # a missed tick is not worth losing the start
            await screen.show(session_views.starting(pc.name, label, doing, int(time.monotonic() - began)), answer=False)
    try:
        r = call.result()
        if first:
            log.info("%s %s on %s → %s in %.1fs%s", "resume" if chat else "new", path, pc.name,
                     r["url"] or ("no link" if r["state"] == "running" else r["state"]), time.monotonic() - began,
                     f"; pane: {r['tail'][-500:]!r}" if r["tail"] else "")
        page, note, life = _outcome(pc, label, r, chat, screen.view)
    except Exception as e:  # tmux/claude missing, ~/.claude.json unwritable, the PC went offline etc.
        log.warning("start %s on %s failed: %r", path, pc.name, e)
        why = f"Could not start: {e}"
        page, note, life = session_views.failed(pc.name, label, why, "", screen.view), \
            (session_views.failed_note(pc.name, label, why), ()), 0
    if not await screen.show(page) and first and screen.panel.view != screen.view:
        await notify(screen.bot, screen.panel, *note, life=life)


def _outcome(pc: Pc, label: str, r: dict, chat: dict | None, retry: str) -> tuple:
    """(the page, the message for when he is elsewhere, how long that message stays) for what open_chat answered."""
    url, tail = r["url"], r["tail"]
    if r["state"] == "stopped":
        line = f"{views.title(pc.name, views.bold(label))}\n○ Stopped while it was starting."
        return (line, [views.back("Projects", f"l:{views.tag(pc.name)}:0")]), (line, ()), READY_NOTE
    if not url and r["state"] == "exited":
        why = session_views.reason(tail)
        return session_views.failed(pc.name, label, why, tail, retry), (session_views.failed_note(pc.name, label, why), ()), 0
    if r["reused"]:  # one session per folder
        state = "● Already running." + (" Stop it first to resume another chat." if chat else "")
    else:
        state = f"● Resumed “{views.esc(views.cut(chat['title'], 60))}”." if chat else "● Started."
    if not url:
        state = f"● Running, but no link after {URL_WAIT} s."
    s = {"name": r["session"], "label": label, "dead": False, "url": url, "since": 0}
    page = session_views.session(pc.name, s, state, views.back("Projects", f"l:{views.tag(pc.name)}:0"), "" if url else tail)
    return page, session_views.ready_note(pc.name, label, url), READY_NOTE


async def listing(screen: Screen, pc: Pc, page: str = "0") -> None:
    found = await soon(screen, pc.call("running"), views.waiting(pc.name, "Sessions"))
    await screen.show(session_views.listing(pc.name, found, int(page)))


async def _session(screen: Screen, pc: Pc, key: str) -> dict | None:
    """The session behind a button. None, with the list shown instead, when it has ended."""
    s = await soon(screen, pc.call("session", key=key), views.waiting(pc.name))
    if s is None:
        await screen.toast("That session has ended.")
        await listing(screen, pc)
    return s


async def show(screen: Screen, pc: Pc, key: str) -> None:
    if s := await _session(screen, pc, key):
        await screen.show(session_views.session(pc.name, s))


async def output(screen: Screen, pc: Pc, key: str) -> None:
    if s := await _session(screen, pc, key):
        await screen.show(session_views.output(pc.name, s))


async def clear(screen: Screen, pc: Pc, key: str) -> None:
    """Takes a session off the list that has ended, or "all" of them. One that runs again since the button was drawn is never stopped."""
    ended = [s["name"] for s in await pc.call("running") if s["dead"] and key in ("all", mark(s["name"]))]
    if ended:
        await pc.call("clear", names=ended)
    else:
        await screen.toast("It runs again, or is gone already.")
    await listing(screen, pc)


async def ask_stop(screen: Screen, pc: Pc, key: str) -> None:
    if s := await _session(screen, pc, key):
        await screen.show(session_views.ask_stop(pc.name, s))


async def stop(screen: Screen, pc: Pc, key: str) -> None:
    if not (s := await _session(screen, pc, key)):
        return
    began = time.monotonic()
    call, first = _once(STOPPING, f"{pc.name}:{s['name']}", lambda: pc.call("stop", 120, names=[s["name"]]))
    if not first:
        await screen.toast("Already stopping it.")
    await screen.show(session_views.stopping(pc.name, s["label"]))
    who = f"{views.bold(s['label'])} on {views.bold(pc.name)}"
    try:
        await asyncio.shield(call)
    except Exception:
        if first and screen.panel.view != screen.view:
            await notify(screen.bot, screen.panel, f"✕ Could not stop {who}.")
        raise
    if first:
        log.info("stopped %s on %s in %.1fs", s["name"], pc.name, time.monotonic() - began)
    if not await screen.show(session_views.stopped(pc.name, s["label"])) and first and screen.panel.view != screen.view:
        await notify(screen.bot, screen.panel, f"✓ Stopped {who}.", life=30, silent=True)
