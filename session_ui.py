"""Claude sessions in the chat: starting or resuming one live in the panel, the running ones, their output and stopping."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict
from contextlib import suppress

from telegram.error import TelegramError

import login_views
import pccall
import session_views
import views
from agent import URL_WAIT, mark
from marks import MARKS
from panel import Screen, finish, soon
from pcs import Entry
from tasks import once

log = logging.getLogger("claude-rc-bot")
TICK = 4                 # seconds between the updates of "◐ Starting…"
READY_NOTE = 600         # seconds after which the message "… is ready" removes itself
OPENING: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)  # one open at a time per folder
# what is being started or stopped: the same tap again waits for it instead of doing it twice
STARTING: dict[str, asyncio.Future] = {}
STOPPING: dict[str, asyncio.Future] = {}


async def start(screen: Screen, pc: Entry, found: dict, chat: dict | None = None) -> None:
    """Starts claude in the folder `found`, or resumes `chat` there. The panel shows it; if he has moved on, a message."""
    label, path = found["label"], found["path"]
    doing = f"Resuming “{views.cut(chat['title'], 50)}”" if chat else "Starting Claude"

    async def open_it() -> dict:
        async with OPENING[f"{pc.name}:{path}"]:  # another chat of this folder waits, then finds the session running
            return await pccall.call(pc, "open_chat", 90, path=path, chat=chat and chat["id"])

    with suppress(TelegramError):  # a picture of the progress is not worth losing the start
        await screen.show(session_views.starting(pc.name, label, doing))
    call, first = once(STARTING, f"{pc.name}:{path}:{chat and chat['id']}", open_it)
    began = time.monotonic()
    while not (await asyncio.wait({call}, timeout=TICK))[0]:
        with suppress(TelegramError):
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
    await _tell(screen, first, page, note, bad=True, life=life)


async def _tell(screen: Screen, first: bool, page: tuple, note: tuple, bad: bool, life: float | None = None) -> None:
    """How it ended, in the panel or beside it, and again while Telegram is silent. Of the same tap twice only one says it."""
    if screen.current or (first and screen.panel.view != screen.view):
        await finish(screen, page, bad, note, life, wait=False)


def _outcome(pc: Entry, label: str, r: dict, chat: dict | None, retry: str) -> tuple:
    """(the page, the message for when he is elsewhere, how long that message stays) for what open_chat answered."""
    url, tail = r["url"], r["tail"]
    if r["state"] == "stopped":
        line = f"{views.title(pc.name, views.bold(label))}\n○ Stopped while it was starting."
        return (line, [views.back("Projects", f"l:{views.tag(pc.name)}:0")]), (line, ()), READY_NOTE
    if not url and r["state"] == "exited":
        program = login_views.missing(tail)
        why, command = login_views.to_install(program) if program else (session_views.reason(tail), "")
        return (session_views.failed(pc.name, label, why, tail, retry, command),
                (session_views.failed_note(pc.name, label, why, command), ()), 0)
    if r["reused"]:  # one session per folder
        state = "● Already running." + (" Stop it first to resume another chat." if chat else "")
    else:
        state = f"● Resumed “{views.esc(views.cut(chat['title'], 60))}”." if chat else "● Started."
    if not url:
        state = f"● Running, but no link after {URL_WAIT} s."
    s = {"name": r["session"], "label": label, "dead": False, "url": url, "since": 0}
    page = session_views.session(pc.name, s, state, views.back("Projects", f"l:{views.tag(pc.name)}:0"), "" if url else tail)
    return page, session_views.ready_note(pc.name, label, url), READY_NOTE


async def listing(screen: Screen, pc: Entry, page: str = "0") -> None:
    found = await soon(screen, pccall.call(pc, "running"), views.waiting(pc.name, "Sessions"))
    await screen.show(session_views.listing(pc.name, found, int(page)))


async def _session(screen: Screen, pc: Entry, key: str) -> dict | None:
    """The session behind a button. None, with the list shown instead, when it has ended."""
    s = await soon(screen, pccall.call(pc, "session", key=key), views.waiting(pc.name))
    if s is None:
        await screen.toast("That session has ended.")
        await listing(screen, pc)
    return s


async def show(screen: Screen, pc: Entry, key: str) -> None:
    if s := await _session(screen, pc, key):
        await screen.show(session_views.session(pc.name, s))


async def output(screen: Screen, pc: Entry, key: str) -> None:
    if s := await _session(screen, pc, key):
        await screen.show(session_views.output(pc.name, s))


async def clear(screen: Screen, pc: Entry, key: str) -> None:
    """Takes a session off the list that has ended, or "all" of them. One that runs again since the button was drawn is never stopped."""
    ended = [s["name"] for s in await pccall.call(pc, "running") if s["dead"] and key in ("all", mark(s["name"]))]
    if ended:
        await pccall.call(pc, "clear", names=ended)
    else:
        await screen.toast("It runs again, or is gone already.")
    await listing(screen, pc)


def _question(pc: Entry, s: dict) -> tuple:
    """"Stop this session?" with a mark that one tap on "Stop it" spends (contracts 26.4)."""
    return session_views.ask_stop(pc.name, s, MARKS.new("y", views.tag(pc.name), mark(s["name"])))


async def ask_stop(screen: Screen, pc: Entry, key: str) -> None:
    if s := await _session(screen, pc, key):
        await screen.show(_question(pc, s))


async def stop(screen: Screen, pc: Entry, key: str, spent: str) -> None:
    state = MARKS.take(spent, "y", views.tag(pc.name), key)
    running = f"{pc.name}:{key}"
    if state == "used" and running not in STOPPING:
        return await screen.toast("Done already.")          # a second tap: the page stays as it is
    if not (s := await _session(screen, pc, key)):
        return
    if state == "unknown":                                  # over 60 s old, or from before a start of the bot
        await screen.toast("That question is old. Here it is again.")
        return await screen.show(_question(pc, s))
    began = time.monotonic()
    call, first = once(STOPPING, running, lambda: pccall.call(pc, "stop", 120, names=[s["name"]]))
    if not first:
        await screen.toast("Already stopping it.")
    with suppress(TelegramError):
        await screen.show(session_views.stopping(pc.name, s["label"]))
    who = f"{views.bold(s['label'])} on {views.bold(pc.name)}"
    try:
        await asyncio.shield(call)
    except Exception as e:  # noqa: BLE001 - whatever failed, he has to see it
        log.error("stop %s on %s failed: %r", s["name"], pc.name, e, exc_info=e)
        return await _tell(screen, first, views.trouble(pc.name, e, screen.view), (f"✕ Could not stop {who}.", ()), bad=True)
    if first:
        log.info("stopped %s on %s in %.1fs", s["name"], pc.name, time.monotonic() - began)
    await _tell(screen, first, session_views.stopped(pc.name, s["label"]), (f"✓ Stopped {who}.", ()), bad=False)
