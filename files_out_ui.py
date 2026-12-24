"""The files of a PC, for the chat (contracts 22.5): only while he allows it in the app. The PC decides that at each request, not this bot."""
from __future__ import annotations

import assist
import files_views
import views
from panel import Screen, background, finish, soon
from pcs import Offline, Pc

SEND = 1800  # seconds for all that is marked


async def _look(screen: Screen, pc: Pc, do: str = "open", **more) -> None:
    async def request(what: str, **args) -> dict:
        return await soon(screen, pc.call("vpc", 30, cmd="chat_files", args={"do": what, **args}), views.waiting(pc.name, "Files"))
    try:
        view = await request(do, **more)
    except RuntimeError as e:
        if do == "open" and not more:
            raise
        await screen.toast(str(e)[:190], alert=True)    # a button from before, or a file that has gone: back to the places
        view = await request("open")
    if not view["until"]:
        await screen.show(files_views.closed(pc.name, (await assist.app(pc))("chat-files")))
        return
    until = str(view["until"])
    await screen.show(files_views.folder(pc.name, view, tell=screen.panel.told.setdefault("out", until) == until))


async def places(screen: Screen, pc: Pc) -> None:
    await _look(screen, pc)


async def folder(screen: Screen, pc: Pc, word: str, page: str) -> None:
    await _look(screen, pc, id=word, page=int(page))


async def mark(screen: Screen, pc: Pc, word: str) -> None:
    await _look(screen, pc, "mark", id=word)


async def unmark(screen: Screen, pc: Pc, word: str, page: str) -> None:
    await _look(screen, pc, "clear", page=int(page), **({} if word == "-" else {"id": word}))


async def send(screen: Screen, pc: Pc) -> None:
    await screen.show(files_views.sending(pc.name))
    background(_send(screen, pc))


async def _send(screen: Screen, pc: Pc) -> None:
    got: dict = {}
    try:
        got = await pc.call("vpc", SEND, cmd="chat_files", args={"do": "send", "chat": screen.panel.chat})
        app = await assist.app(pc)
        page = files_views.sent(pc.name, got, app("files")) if "sent" in got else files_views.closed(pc.name, app("chat-files"))
    except Offline:
        page = files_views.lost(pc.name)
    except Exception as e:  # noqa: BLE001 - whatever failed, he has to see it
        page = views.broke(pc.name, str(e) or type(e).__name__, f"fl:{views.tag(pc.name)}")
    if screen.current and got.get("sent"):
        screen.panel.move_down()                        # the files have come under it
    await finish(screen, page, bad=not got.get("sent") or bool(got["failed"] or got["too_large"]))
