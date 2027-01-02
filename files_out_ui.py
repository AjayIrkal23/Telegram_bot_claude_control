"""The files of a PC, for the chat (contracts 22.5): only while he allows it in the app. The PC decides that at each request, not this bot."""
from __future__ import annotations

import time
from contextlib import suppress
from types import SimpleNamespace

from telegram import InlineKeyboardButton as Btn
from telegram.error import TelegramError

import assist
import chatfiles
import files_views
import files_work
import pccall
import views
from panel import Screen, background, soon
from pcs import Entry, Offline

LOOK = 30    # seconds for a page of the files: a program of a PC that hangs must not hold the chat
SEND = 1800  # seconds for all that is marked
NOTHING = "Nothing is marked."   # the agent's sentence (vpc/agent/areas/chatfiles.py) when what was marked has gone already
ANSWERED = 60                    # seconds in which a tap again on "Send" shows how the first one ended
SENDING: dict[tuple[int, str], SimpleNamespace] = {}    # (chat, PC) -> the screen that shows that the files are on their way
LAST: dict[tuple[int, str], dict] = {}  # (chat, PC) -> the folder and page that he saw last. In memory only: without it he lands at the places


async def _look(screen: Screen, pc: Entry, do: str = "open", **more) -> None:
    key = screen.panel.chat, pc.name

    async def request(what: str, **args) -> dict:
        job = files_work.call(pc, "vpc", LOOK, cmd="chat_files", args={"do": what, **args})
        return await soon(screen, job, views.waiting(pc.name, "Files"))
    try:
        view = await request(do, **more)
    except RuntimeError as e:
        if do == "open" and not more:
            raise
        await screen.toast(str(e)[:190], alert=True)    # too many marked, a file that has gone: he stays where he was
        try:
            view = await request("open", **LAST.get(key, {}))
        except RuntimeError:                            # that is from before too: back to the places
            view = await request("open")
    LAST[key] = {"id": view["id"], "page": view["page"]} if view.get("id") else {}
    if not view["until"]:
        await screen.show(files_views.closed(pc.name, (await assist.app(pc))("chat-files")))
        return
    until = str(view["until"])
    await screen.show(files_views.folder(pc.name, view, tell=screen.panel.told.setdefault("out", until) == until))


async def places(screen: Screen, pc: Entry) -> None:
    await _look(screen, pc)


async def folder(screen: Screen, pc: Entry, word: str, page: str) -> None:
    await _look(screen, pc, page=int(page), **({} if word == "-" else {"id": word}))     # "-": the places


async def mark(screen: Screen, pc: Entry, word: str) -> None:
    await _look(screen, pc, "mark", id=word)


async def unmark(screen: Screen, pc: Entry, word: str, page: str) -> None:
    await _look(screen, pc, "clear", page=int(page), **({} if word == "-" else {"id": word}))


async def send(screen: Screen, pc: Entry) -> None:
    """A second tap, while the files are on their way: this screen shows how it ends."""
    key = screen.panel.chat, pc.name
    work = SENDING.get(key)
    if work:
        work.screen = screen            # before the popup: the end may come while that is on its way
        await screen.toast("They are on their way already.")
        if SENDING.get(key) is not work:
            return                      # the end has its page already
    else:
        SENDING[key] = work = SimpleNamespace(screen=screen)
        # kept with the questions: a start of the bot must not leave "Sending…" for good. `state`: sending, sent (`page` is the end), done
        work.note = {"id": f"out-{pc.name}", "by": assist.here().name, "state": "sending", "files": [], "target": [pc.name],
                     "panel": screen.panel.message}
        work.before = chatfiles.kept_files(screen.panel.chat, work.note["id"])
        _keep(screen.panel.chat, work.note)
        background(_send(work, pc), counts=True)
    await screen.show(files_views.sending(pc.name))
    if SENDING.get(key) is work:
        files_work.shown_in(screen, work.note)


def _keep(chat: int, note: dict) -> None:
    with suppress(OSError):             # a full disk must not stop the files
        chatfiles.keep_files(chat, note)


def _told(chat: int, note: dict) -> None:
    """He has the end. Not when he has begun to send again since: that one is still on its way. The page stays for a second tap."""
    with suppress(OSError):
        if chatfiles.kept_files(chat, note["id"]) == note:
            chatfiles.keep_files(chat, note | {"state": "done"})


def _page(note: dict) -> tuple[str, list]:
    return note["page"][0], [[Btn.de_json(b, None) for b in row] for row in note["page"][1]]


def _under_them(screen: Screen, note: dict) -> None:
    """The end comes under the files that have arrived. The note has to say so too, else a start of the bot takes him to be on another page."""
    if screen.current:
        screen.panel.move_down()
        screen.panel.save()
        files_work.shown_in(screen, note)


async def restarted(screen: Screen, pc: Entry, note: dict) -> None:
    """After a start of the bot: the end, or that it cannot know how far the sending came."""
    page = files_views.lost(pc.name, "The bot was started again while files were going out.")
    if note["state"] == "sent":
        page = _page(note)
    _under_them(screen, note)
    if await files_work.tell(screen, page, bad=note.get("bad", True)):
        _told(screen.panel.chat, note)


async def _send(work: SimpleNamespace, pc: Entry) -> None:
    got: dict = {}
    chat = work.screen.panel.chat
    try:
        got = await pccall.call(pc, "vpc", SEND, cmd="chat_files", args={"do": "send", "chat": chat})
        app = await assist.app(pc)
        page = files_views.sent(pc.name, got, app("files")) if "sent" in got else files_views.closed(pc.name, app("chat-files"))
    except Offline:
        page = files_views.lost(pc.name)
    except Exception as e:  # noqa: BLE001 - whatever failed, he has to see it
        before = work.before
        if str(e) == NOTHING and before and before.get("page") and time.time() - before.get("at", 0) < ANSWERED:
            _keep(chat, before | {"state": "done"})     # a tap again: they have gone, and this is how that ended
            with suppress(TelegramError):
                await work.screen.show(_page(before))
            return
        page = views.broke(pc.name, str(e) or type(e).__name__, f"fl:{views.tag(pc.name)}")
    finally:
        SENDING.pop((chat, pc.name), None)
    if got.get("sent"):
        _under_them(work.screen, work.note)
    bad = not got.get("sent") or bool(got["failed"] or got["too_large"])
    note = work.note | {"state": "sent", "page": [page[0], [[b.to_dict() for b in row] for row in page[1]]], "bad": bad, "at": time.time()}
    _keep(chat, note)
    if await files_work.tell(work.screen, page, bad):
        _told(chat, note)
