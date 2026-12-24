"""Files that he sends into the chat: one question for all that come together, then into a folder of a PC (contracts 22.4). What waits for his answer
is kept by files_kept.py."""
from __future__ import annotations

import asyncio
import logging
import secrets
import time
from contextlib import suppress
from types import SimpleNamespace

from telegram.error import TelegramError

import assist
import chatfiles
import files_kept as kept
import files_views
import views
from panel import AGAIN, SOON, Panel, Screen, background, finish, panel_for
from pcs import PCS, Offline, Pc
from ui import pc_named
from vpc.common.files.names import clean_name

log = logging.getLogger("claude-rc-bot")
GATHER = 2.0                    # seconds: files that come closer together than this are one question
BRING = 300                     # seconds that a PC has to fetch one file
PACE = 2.5                      # seconds between two updates of the page while files are on their way
SENT = ("file_id", "name", "size", "kind", "at", "message")     # what a PC needs to know of a file
KINDS = ("animation", "document", "video", "audio", "voice", "video_note")     # an animation comes with a document too
UNSAVED: dict[str, str] = {}    # question -> why its files could not be noted
RUNNING: dict[str, SimpleNamespace] = {}    # question -> its work: the screen that shows it, and the page


def _file(message) -> dict:
    kind = next((kind for kind in KINDS if getattr(message, kind, None)), "photo")
    got = message.photo[-1] if kind == "photo" else getattr(message, kind)     # the last photo is the largest
    name = getattr(got, "file_name", None)
    return {"file_id": got.file_id, "name": clean_name(name) if name else "", "size": got.file_size, "kind": kind,
            "at": int(message.date.timestamp()), "message": message.message_id}


async def take(panel: Panel, message) -> str | None:
    """Notes the file of a message with the question that waits, else with a new one. Gives the question to the last of those that come together."""
    me = assist.here().name
    q = kept.open_one(panel.chat) or {"id": secrets.token_hex(4), "by": me, "state": "new", "files": []}
    if message.message_id not in [f["message"] for f in q["files"]]:
        q["files"].append(_file(message))
    try:
        chatfiles.keep_files(panel.chat, q)
    except OSError as e:
        log.error("files were not noted: %s", e)
        UNSAVED[q["id"]] = f"{me} could not note all of these files ({e.strerror}). They are still in the chat: send them again later."
    panel.arrived += 1
    number = panel.arrived
    await asyncio.sleep(GATHER)
    return q["id"] if number == panel.arrived else None


async def _joins(screen: Screen, question: str) -> bool:
    """A second tap, while the files are on their way: this screen shows them from now on."""
    if work := RUNNING.get(question):
        await screen.toast("They are on their way already.")
        work.screen = screen
        await screen.show(work.page)
    return bool(work)


async def _over(screen: Screen, question: str) -> None:
    kept.answered(screen.panel, question)
    kept.change(screen.panel.chat, question, state="done")
    await screen.show(files_views.over())


async def ask(screen: Screen, _: Pc, question: str) -> None:
    """Where to? Drawn as soon as a PC has answered; one that is off is not offered."""
    panel, chat, me = screen.panel, screen.panel.chat, assist.here().name
    if question in UNSAVED:
        raise RuntimeError(UNSAVED[question])
    q = await kept.find(chat, question)
    if await _joins(screen, question):
        return
    if q is None or q["state"] == "done":
        return await _over(screen, question)
    kept.waits(panel, kept.change(chat, question, by=me, files=[f for f in q["files"] if not f.get("saved")]))
    offers: dict[str, list] = {}
    pages: dict[str, dict | None] = {}

    async def offer(pc: Pc) -> None:
        folders, page, _ = await asyncio.gather(pc.call("targets", assist.ASK), assist.pages(pc), kept.strike(chat, question, pc),
                                                return_exceptions=True)
        pages.update(page)
        if isinstance(folders, list):
            offers[pc.name] = folders

    waiting = {asyncio.ensure_future(offer(pc)): pc.name for pc in PCS}
    await asyncio.wait(waiting, timeout=SOON)
    while True:
        asked = [name for task, name in waiting.items() if not task.done()]
        q = chatfiles.kept_files(chat, question)
        if not q or not q["files"]:
            return await _over(screen, question)
        kept.waits(panel, q)
        app = next((assist.address(pages, pc.name) for pc in PCS if (pages.get(pc.name) or {}).get("up")), lambda view: None)
        listed = [(pc.name, offers[pc.name]) for pc in PCS if pc.name in offers]
        tell = panel.told.setdefault("in", question) == question
        if not await screen.show(files_views.question(me, q, listed, asked, app, tell), answer=not asked):
            return
        q = chatfiles.kept_files(chat, question)
        if q["state"] in ("busy", "done"):              # he was faster than this page
            return
        nothing = all(files_views.large(f) for f in q["files"])         # to decide: that they are too large is said
        q = kept.change(chat, question, state="done" if nothing else "asked")
        if not asked:
            return kept.share(chat, q)
        await asyncio.wait([task for task in waiting if not task.done()], return_when=asyncio.FIRST_COMPLETED)


async def cancel(screen: Screen, _: Pc, question: str) -> None:
    chat = screen.panel.chat
    if await _joins(screen, question):
        return
    await kept.find(chat, question)
    kept.answered(screen.panel, question)
    if q := kept.change(chat, question, state="done", by=assist.here().name):
        kept.share(chat, q)
    await screen.show(files_views.cancelled())


async def put(screen: Screen, pc: Pc, question: str, key: str) -> None:
    """Brings the files into a folder of `pc`. That PC decides whether the folder takes any."""
    q = await kept.find(screen.panel.chat, question)
    if await _joins(screen, question):
        return
    if q is None or q["state"] == "done":
        return await _over(screen, question)
    kept.answered(screen.panel, question)
    q |= {"by": assist.here().name, "state": "busy", "target": [pc.name, key], "panel": screen.panel.message}
    with suppress(OSError):                             # a full disk here does not keep them from the other PC
        chatfiles.keep_files(screen.panel.chat, q)
    _start(screen, pc, q)


def _start(screen: Screen, pc: Pc, q: dict) -> None:
    """In the background: a bot that has to stop does not wait for twenty files, it goes on with them at its next start."""
    RUNNING[q["id"]] = work = SimpleNamespace(screen=screen, page=views.waiting(pc.name, "Files"))
    background(_work(work, pc, q))


async def _work(work: SimpleNamespace, pc: Pc, q: dict) -> None:
    chat = work.screen.panel.chat
    try:
        await _bring(work, pc, q)
        page = files_views.result(pc.name, q, await assist.app(pc))
    except Exception as e:  # noqa: BLE001 - whatever failed, he has to see it
        log.error("files to %s: %r", pc.name, e, exc_info=e)
        page = views.broke(pc.name, str(e) or type(e).__name__, f"fq:{views.tag(pc.name)}:{q['id']}")
    finally:
        RUNNING.pop(q["id"], None)
    kept.share(chat, q)
    await finish(work.screen, page, bad=any(not f.get("saved") for f in q["files"]))


async def _bring(work: SimpleNamespace, pc: Pc, q: dict) -> None:
    """One after another. That PC knows what it has saved: asked for the same file again, it does not save it twice."""
    chat, drawn = work.screen.panel.chat, 0.0
    left = [f for f in q["files"] if not f.get("saved") and not files_views.large(f)]
    for number, f in enumerate(left, 1):
        work.page = files_views.progress(pc.name, number, len(left), f)
        if not drawn or time.monotonic() - drawn >= PACE:
            drawn = time.monotonic()
            with suppress(TelegramError):               # a missed picture of the progress is not worth losing the work
                await work.screen.show(work.page, answer=False)
        try:
            f["saved"] = await pc.call("receive", BRING, file={part: f.get(part) for part in SENT}, target=q["target"][1])
            f.pop("why", None)
        except Offline:
            for rest in left[number - 1:]:
                rest["why"] = f"{pc.name} does not answer."
            break
        except Exception as e:  # noqa: BLE001 - the page names the file and says why
            f["why"] = str(e) or type(e).__name__
        with suppress(OSError):                         # a full disk here: after a restart that PC is asked again, see above
            chatfiles.keep_files(chat, q)
    q["state"] = "partly" if any(not f.get("saved") for f in left) else "done"
    with suppress(OSError):
        chatfiles.keep_files(chat, q)
    log.info("files to %s: %s of %s%s", pc.name, sum(1 for f in left if f.get("saved")), len(left),
             "".join(f"; {why}" for why in {f["why"] for f in left if f.get("why")}))


def _screen(bot, panel: Panel, question: str) -> Screen:
    return Screen(bot, panel, f"fq:{views.tag(assist.here().name)}:{question}")


async def ask_below(bot, panel: Panel, question: str, guarded, pauses: tuple = ()) -> None:
    """The question as a new panel under his files. Again, in the background, while Telegram does not take it: files that nobody asks about would
    be lost without a word. `guarded` is bot.guarded."""
    pauses = pauses or AGAIN
    await asyncio.sleep(pauses[0])
    if question not in UNSAVED and (chatfiles.kept_files(panel.chat, question) or {}).get("state") not in ("new", "asked"):
        return
    panel.move_down()
    screen = _screen(bot, panel, question)
    try:
        await guarded(screen, assist.here(), ask(screen, assist.here(), question))
    except TelegramError as e:
        log.warning("the question about files was not shown yet: %s", e)
        if pauses[1:]:
            background(ask_below(bot, panel, question, guarded, pauses[1:]))


async def wake(app, guarded) -> None:
    """After a start of the bot: asks what it had not asked yet, and goes on with what was on its way."""
    for chat, q in chatfiles.questions():
        if q.get("by") != assist.here().name or q.get("state") not in ("new", "busy"):
            continue
        panel = panel_for(SimpleNamespace(chat_data=app.chat_data[chat]), chat)
        if q["state"] == "new" or not (pc := pc_named(q["target"][0])):
            kept.change(chat, q["id"], state="new")
            background(ask_below(app.bot, panel, q["id"], guarded))
            continue
        screen = _screen(app.bot, panel, q["id"])
        if q.get("panel") != panel.message:
            panel.seq += 1                              # he had moved on to another page: the end comes as a message beside it
        _start(screen, pc, q)
