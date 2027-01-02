"""The folders of a PC: the list and the search in it, one folder, its past chats, and starting a session there."""
from __future__ import annotations

import account
import pccall
import project_views
import session_ui
import session_views
import views
from agent import mark
from panel import Screen, soon
from pcs import Entry


async def projects(screen: Screen, pc: Entry, page: str = "0", query: str = "") -> None:
    if account.CODE_RE.fullmatch(query):    # the code of a login that waits no more: not searched for, and not repeated
        return await screen.show(project_views.no_code(pc.name))
    listing = await soon(screen, pccall.call(pc, "projects"), views.waiting(pc.name, "Projects"))
    await screen.show(project_views.projects(pc.name, listing, int(page), query))


async def search(screen: Screen, pc: Entry, page: str, query: str) -> None:
    await projects(screen, pc, page, query)


async def _find(screen: Screen, pc: Entry, key: str) -> dict | None:
    """The folder behind a button. None, with the list shown instead, when it is not there any more."""
    found = await soon(screen, pccall.call(pc, "find", key=key), views.waiting(pc.name))
    if found is None:
        await screen.toast("That folder is not there any more.", alert=True)
        await projects(screen, pc)
    return found


async def project(screen: Screen, pc: Entry, key: str) -> None:
    """A tapped folder: with a session, its page (one session per folder); else new chat or a past one."""
    if (found := await _find(screen, pc, key)) is None:
        return
    s = found["session"]
    if s:
        await screen.show(session_views.session(pc.name, s, back_row=views.back("Projects", f"l:{views.tag(pc.name)}:0")))
    else:
        await screen.show(project_views.project(pc.name, found["label"], key))


async def chats(screen: Screen, pc: Entry, key: str, page: str) -> None:
    if (found := await _find(screen, pc, key)) is None:
        return
    past = await soon(screen, pccall.call(pc, "chats", 40, path=found["path"]), views.waiting(pc.name, views.bold(found["label"])))
    await screen.show(project_views.chats(pc.name, found["label"], key, past, int(page)))


async def new(screen: Screen, pc: Entry, key: str) -> None:
    if (found := await _find(screen, pc, key)) is not None:
        await session_ui.start(screen, pc, found)


async def resume(screen: Screen, pc: Entry, key: str, chat_key: str) -> None:
    if (found := await _find(screen, pc, key)) is None:
        return
    past = await soon(screen, pccall.call(pc, "chats", 40, path=found["path"]), views.waiting(pc.name, views.bold(found["label"])))
    chat = next((c for c in past if mark(c["id"]) == chat_key), None)
    if chat is None:
        await screen.toast("That chat is not there any more.", alert=True)
        return await screen.show(project_views.chats(pc.name, found["label"], key, past))
    await session_ui.start(screen, pc, found, chat)
