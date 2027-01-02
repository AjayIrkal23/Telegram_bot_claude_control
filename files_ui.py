"""Files that he sends into the chat: one question for all that come together, then into a folder of a PC (contracts 22.4). What waits for his answer
is kept by files_kept.py, what runs after it is files_work.py."""
from __future__ import annotations

import asyncio
import logging
import secrets
from contextlib import suppress
from types import SimpleNamespace

from telegram.error import TelegramError

import assist
import chatfiles
import files_kept as kept
import files_out_ui
import files_views
import files_work
import pccall
import peerway
import ui
import views
from panel import AGAIN, SOON, Panel, Screen, background, panel_for
from pcs import Entry
from ui import pc_named
from vpc.common.files.names import clean_name

log = logging.getLogger("claude-rc-bot")
GATHER = 2.0                    # seconds: files that come closer together than this are one question
KINDS = ("animation", "document", "video", "audio", "voice", "video_note")     # an animation comes with a document too
UNSAVED: dict[int, tuple[list[dict], str]] = {}     # chat -> files that could not be noted (a full disk), and why


def _file(message) -> dict:
    kind = next((kind for kind in KINDS if getattr(message, kind, None)), "photo")
    got = message.photo[-1] if kind == "photo" else getattr(message, kind)     # the last photo is the largest
    name = getattr(got, "file_name", None)
    return {"file_id": got.file_id, "name": clean_name(name) if name else "", "size": got.file_size, "kind": kind,
            "at": int(message.date.timestamp()), "message": message.message_id}


async def take(panel: Panel, message) -> str | None:
    """Notes the file of a message. Gives the question to the last of those that come together."""
    question = _note(panel.chat, _file(message))
    panel.arrived += 1
    number = panel.arrived
    await asyncio.sleep(GATHER)
    return question if number == panel.arrived else None


def _note(chat: int, *new: dict) -> str:
    """Puts files to the question that waits, else to a new one, and with them those that could not be noted before. Gives the question."""
    me, files = assist.here().name, [*UNSAVED.pop(chat, ([], ""))[0], *new]
    q = {"id": secrets.token_hex(4), "by": me, "state": "new", "files": []}
    try:
        q = kept.open_one(chat) or q
        q["files"] += [f for f in files if f["message"] not in [one["message"] for one in q["files"]]]
        chatfiles.keep_files(chat, q)
    except OSError as e:
        log.error("files were not noted: %s", e)
        UNSAVED[chat] = files, (f"{me} could not note all of these files ({e.strerror}). They are still in the chat: try again, "
                                "or send them again later.")
    return q["id"]


async def _over(screen: Screen, question: str) -> None:
    kept.answered(screen.panel, question)
    known = kept.change(screen.panel.chat, question, state="done")
    await screen.show(files_views.over(bool(known)))


def _elsewhere(q: dict) -> bool:
    """Another PC has taken these files and brings them."""
    return q["state"] == "busy" and q["by"] != assist.here().name


async def ask(screen: Screen, _: Entry, question: str) -> None:
    """Where to? This PC's folders, and those of each PC whose peer link stands: that one gets a copy before the page is drawn. A PC
    without a link has the way there instead. Without the app and with no other PC there is nothing to ask."""
    panel, chat, me = screen.panel, screen.panel.chat, assist.here()
    if chat in UNSAVED:                                 # again: there may be room by now
        question = _note(chat)
        if chat in UNSAVED:
            raise RuntimeError(UNSAVED[chat][1])
    if await files_work.joins(screen, question):
        return
    q = chatfiles.kept_files(chat, question)
    if q is None or q["state"] == "done":
        return await _over(screen, question)
    if _elsewhere(q):
        return await screen.show(files_views.elsewhere(q["by"]))
    q = kept.change(chat, question, by=me.name, news=False, files=[f for f in q["files"] if not f.get("saved")],
                    state="new" if q["state"] == "busy" else q["state"])
    kept.waits(panel, q)
    pcs = pccall.listed()
    others = [pc for pc in pcs if pc.name != me.name]
    good = any(not files_views.large(f) for f in q["files"])
    if good and not others and await files_work.call(me, "app_page", assist.ASK) is None:
        return await put(screen, me, question, chatfiles.FIRST)
    offers: dict[str, list] = {}
    apps: dict = {}

    async def folders(pc: Entry) -> list | None:
        if pc.name == me.name:
            return await files_work.call(pc, "targets", assist.ASK)
        if not good:                                    # nothing to decide, so no copy
            return None
        kept.gave(chat, question, pc.name)
        found = await peerway.targets(pc)
        return found if found is not None and await kept.give(pc, chat, chatfiles.kept_files(chat, question)) else None

    async def offer(pc: Entry) -> None:
        found, app = await asyncio.gather(folders(pc), assist.app(pc), return_exceptions=True)
        if isinstance(found, list):
            offers[pc.name] = found
        if callable(app):
            apps[pc.name] = app

    waiting = {asyncio.ensure_future(offer(pc)): pc.name for pc in pcs}
    await asyncio.wait(waiting, timeout=SOON)
    while screen.current:                               # else what he did meanwhile decides about the question and its button on the first page
        asked = [name for task, name in waiting.items() if not task.done()]
        q = chatfiles.kept_files(chat, question)
        if not q or not q["files"]:
            return await _over(screen, question)
        kept.waits(panel, q)
        mine_first = sorted(pcs, key=lambda pc: pc.name != me.name)     # "Another folder" means one of the PC that the chat is on
        app = next((apps[pc.name] for pc in mine_first if pc.name in apps and apps[pc.name]("files")), lambda view: None)
        listed = [(pc.name, offers[pc.name]) for pc in pcs if pc.name in offers]
        away = [] if asked else [pc.name for pc in others if pc.name not in offers]
        tell = panel.told.setdefault("in", question) == question
        if not await screen.show(files_views.question(me.name, q, listed, asked, app, tell, away), answer=not asked):
            return
        q = chatfiles.kept_files(chat, question)
        if q["state"] in ("busy", "done"):              # he was faster than this page
            return
        nothing = all(files_views.large(f) for f in q["files"])         # to decide: that they are too large is said
        q = kept.change(chat, question, state="done" if nothing else "asked", away=bool(away))
        if not asked:
            return
        # those that this page still asks: one may have answered while it was drawn, and is on the next one then
        await asyncio.wait([task for task, name in waiting.items() if name in asked], return_when=asyncio.FIRST_COMPLETED)


async def cancel(screen: Screen, _: Entry, question: str) -> None:
    chat = screen.panel.chat
    if await files_work.joins(screen, question):
        return
    q = chatfiles.kept_files(chat, question)
    if q is None or q["state"] == "done":               # an old button: what has been saved must not be called "not saved"
        return await _over(screen, question)
    if _elsewhere(q):
        return await screen.show(files_views.elsewhere(q["by"]))
    kept.answered(screen.panel, question)
    q = kept.change(chat, question, state="done", news=False, by=assist.here().name) or q
    kept.share(chat, q)
    rest = [f for f in q["files"] if not f.get("saved")]
    await screen.show(files_views.cancelled(len(rest) if len(rest) < len(q["files"]) else 0, len(q["files"])))


async def put(screen: Screen, pc: Entry, question: str, key: str) -> None:
    """Brings the files into a folder of `pc`. That PC decides whether the folder takes any."""
    if await files_work.joins(screen, question):
        return
    q = chatfiles.kept_files(screen.panel.chat, question)
    if q is None or q["state"] == "done":
        return await _over(screen, question)
    if _elsewhere(q):
        return await screen.show(files_views.elsewhere(q["by"]))
    kept.answered(screen.panel, question)
    if q.get("target") != [pc.name, key]:               # an old button: what lies in another folder by now is not brought a second time
        q["files"] = [f for f in q["files"] if not f.get("saved")]
    me = assist.here().name
    if q["by"] != me:                                   # a copy: the PC that asked is told how these files end
        q["from"] = q["by"]
    q |= {"by": me, "state": "busy", "news": False, "target": [pc.name, key], "panel": screen.panel.message}
    with suppress(OSError):                             # a full disk here does not keep the files from being saved
        chatfiles.keep_files(screen.panel.chat, q)
    kept.share(screen.panel.chat, q)
    files_work.start(screen, pc, q)


def _screen(bot, panel: Panel, question: str) -> Screen:
    return Screen(bot, panel, f"fq:{views.tag(assist.here().name)}:{question}")


async def ask_below(bot, panel: Panel, question: str, guarded, pauses: tuple = ()) -> None:
    """The question as a new panel under his files. Again, in the background, while Telegram does not take it: files that nobody asks about would
    be lost without a word. `guarded` is bot.guarded."""
    pauses = pauses or AGAIN
    await asyncio.sleep(pauses[0])
    if panel.chat not in UNSAVED and (chatfiles.kept_files(panel.chat, question) or {}).get("state") not in ("new", "asked"):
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
    """After a start of the bot: asks what it had not asked yet, asks again about files that a stop broke off, and tells an end that he has
    not heard."""
    for chat, q in chatfiles.questions():
        # a tap may have been heard before this: what this process is at work on goes on by itself
        if q["id"] in files_work.RUNNING or q["id"].startswith("out-") and (chat, q["id"][4:]) in files_out_ui.SENDING:
            continue
        if q.get("by") == assist.here().name and q.get("state") == "asked" and q.get("given"):
            with suppress(OSError):                     # another PC may have saved them while this one was off, and none is asked
                kept.change(chat, q["id"], old=True)
        if q.get("by") != assist.here().name or not (q.get("state") in ("new", "busy", "sending", "sent") or q.get("news")):
            continue
        if chat not in ui.ALLOWED or not kept.usable(q):    # nobody else gets a page, and a bad entry must not stop the others
            log.warning("a kept question about files was skipped")
            continue
        panel = panel_for(SimpleNamespace(chat_data=app.chat_data[chat]), chat)
        # nothing is done again by itself after a stop (contracts 26.3); when all are saved already, only the end is missing
        again = q["state"] == "new" or (q["state"] == "busy" and any(not f.get("saved") and not files_views.large(f) for f in q["files"]))
        pc = None if again else pc_named(q["target"][0])
        if pc is None and not q["files"]:               # out of a PC that is not one of ours any more
            kept.change(chat, q["id"], state="done")
            continue
        if pc is None:
            kept.change(chat, q["id"], state="new", news=False)
            background(ask_below(app.bot, panel, q["id"], guarded))
            continue
        screen = _screen(app.bot, panel, q["id"])
        if q.get("panel") != panel.message:
            panel.seq += 1                              # he had moved on to another page: the end comes as a message beside it
        if q["state"] == "busy":
            files_work.start(screen, pc, q)
        elif q["state"] in ("sending", "sent"):         # out of a PC: nothing to go on with, but he has to hear it
            background(files_out_ui.restarted(screen, pc, q))
        else:
            background(files_work.report(screen, pc, q))
