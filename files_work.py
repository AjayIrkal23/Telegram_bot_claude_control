"""What runs by itself once he has tapped: files on their way into a PC, and telling him how a transfer ended. A tap does not wait for it, and
a bot that has to stop neither: it goes on at its next start (files_ui.wake)."""
from __future__ import annotations

import asyncio
import logging
import time
from contextlib import suppress
from types import SimpleNamespace

from telegram.error import TelegramError

import assist
import chatfiles
import files_kept as kept
import files_views
import pccall
import views
from panel import Screen, background, finish
from pcs import Entry, Offline

log = logging.getLogger("claude-rc-bot")
BRING = 360                     # seconds that a PC has for one file: more than it allows itself, so that its own reason comes first
PACE = 2.5                      # seconds between two updates of the page while files are on their way
TELLS = 72                      # one `finish` tries for a good quarter of an hour: this is about a day
SENT = ("file_id", "name", "size", "kind", "at", "message")     # what a PC needs to know of a file
RUNNING: dict[str, SimpleNamespace] = {}    # question -> its work: the screen that shows it, the page, the question itself


async def call(pc: Entry, op: str, wait: float, **args):
    """`pccall.call` that ends after `wait` itself, without the seconds on top: the question about files does not wait longer."""
    try:
        return await asyncio.wait_for(pccall.call(pc, op, wait, **args), wait)
    except asyncio.TimeoutError:
        raise Offline(pc.name) from None


async def joins(screen: Screen, question: str) -> bool:
    """A second tap, while the files are on their way: this screen shows them from now on."""
    work = RUNNING.get(question)
    if work:
        work.screen = screen                            # before the popup: the end may come while that is on its way
        await screen.toast("They are on their way already.")
        if RUNNING.get(question) is work:               # else the end has its page already
            await _draw(work)
    return bool(work)


def start(screen: Screen, pc: Entry, q: dict) -> None:
    RUNNING[q["id"]] = work = SimpleNamespace(screen=screen, page=views.waiting(pc.name, "Files"), q=q)
    background(_work(work, pc, q), counts=True)


async def _result(pc: Entry, q: dict) -> tuple[str, list]:
    """With one PC that has no app, From Telegram is the only folder: "Somewhere else" would be a button to nowhere."""
    elsewhere = len(pccall.listed()) > 1
    if not elsewhere:
        with suppress(Exception):               # an app that does not say is taken to be there
            elsewhere = await call(pc, "app_page", assist.ASK) is not None
    return files_views.result(pc.name, q, await assist.app(pc), elsewhere)


async def _draw(work: SimpleNamespace) -> None:
    await work.screen.show(work.page, answer=False)
    if RUNNING.get(work.q["id"]) is work:
        shown_in(work.screen, work.q)


def shown_in(screen: Screen, q: dict) -> None:
    """Notes the message that says "on the way". After a start of the bot the end takes its place, else it would say so for good."""
    if screen.current and q.get("panel") != screen.panel.message:
        q["panel"] = screen.panel.message
        with suppress(OSError):
            chatfiles.keep_files(screen.panel.chat, q)


async def _work(work: SimpleNamespace, pc: Entry, q: dict) -> None:
    chat = work.screen.panel.chat
    try:
        await _bring(work, pc, q)
        page = await _result(pc, q)
    except Exception as e:  # noqa: BLE001 - whatever failed, he has to see it
        log.error("files to %s: %r", pc.name, e, exc_info=e)
        page = views.broke(pc.name, str(e) or type(e).__name__, f"fq:{views.tag(pc.name)}:{q['id']}")
    finally:
        RUNNING.pop(q["id"], None)
    kept.share(chat, q)
    await _end(work.screen, q, page)


async def _bring(work: SimpleNamespace, pc: Entry, q: dict) -> None:
    """One after another. That PC knows what it has saved: asked for the same file again, it does not save it twice."""
    chat, drawn = work.screen.panel.chat, 0.0
    left = [f for f in q["files"] if not f.get("saved") and not files_views.large(f)]
    for number, f in enumerate(left, 1):
        work.page = files_views.progress(pc.name, number, len(left), f)
        if not drawn or time.monotonic() - drawn >= PACE:
            drawn = time.monotonic()
            with suppress(TelegramError):               # a missed picture of the progress is not worth losing the work
                await _draw(work)
        try:
            f["saved"] = await call(pc, "receive", BRING, file={part: f.get(part) for part in SENT}, target=q["target"][1])
            f.pop("why", None)
        except Offline:
            for rest in left[number - 1:]:
                rest["why"] = f"{pc.name} does not answer."
            break
        except Exception as e:  # noqa: BLE001 - the page names the file and says why
            f["why"] = str(e) or type(e).__name__
        with suppress(OSError):                         # a full disk here: after a restart that PC is asked again, see above
            chatfiles.keep_files(chat, q)
    q["state"], q["news"] = "partly" if any(not f.get("saved") for f in left) else "done", True   # news: he has not heard how it ended
    with suppress(OSError):
        chatfiles.keep_files(chat, q)
    log.info("files to %s: %s of %s%s", pc.name, sum(1 for f in left if f.get("saved")), len(left),
             "".join(f"; {why}" for why in {f["why"] for f in left if f.get("why")}))


async def report(screen: Screen, pc: Entry, q: dict) -> None:
    """After a start of the bot: the files are where they are, and he has not heard of it yet."""
    await _end(screen, q, await _result(pc, q))


async def _end(screen: Screen, q: dict, page: tuple[str, list]) -> None:
    if await tell(screen, page, bad=any(not f.get("saved") for f in q["files"])):
        with suppress(OSError):
            kept.change(screen.panel.chat, q["id"], news=False)


async def tell(screen: Screen, page: tuple[str, list], bad: bool = False) -> bool:
    """`panel.finish`, again and again: it gives up after a quarter of an hour, and then only his next tap would bring the end of a transfer.
    False: he has not got the page. What `finish` could not tell stands in `panel.owed` until he has it, by whatever way."""
    panel = screen.panel
    panel.owed = [news for news in panel.owed if news[0] != page[0]]    # the same end from before a start of the bot: told once
    for _ in range(TELLS):
        await finish(screen, page, bad)
        if page[0] not in [news[0] for news in panel.owed]:
            return True
    log.error("the end of a transfer could not be shown")
    return False
