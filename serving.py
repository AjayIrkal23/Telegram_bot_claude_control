"""How the bot runs (contracts 26): the listener of `listener.py`, what the other PCs say over the peer link, and the menu button of a PC
that stands by. `bot.main` gives it the application and what goes with listening."""
from __future__ import annotations

import asyncio
import os
import ssl
import time
from pathlib import Path

from telegram.ext import Application, ApplicationBuilder
from telegram.request import HTTPXRequest

import agent
import book as books
import listener
import panel
import pcs_ui
import peerway
import ui
import vpc_menu
from pcs import PCS

FOLDER = Path.home() / ".local/state/claude-rc-bot"       # the book and the sign of life (contracts 26.2, rule 7, and 26.3)
TICK = 10


def builder(token: str) -> ApplicationBuilder:
    """Its connections trust the certificates of the system: an office may have one of its own there."""
    trust = ssl.create_default_context()

    def request(connections: int) -> HTTPXRequest:
        return HTTPXRequest(connection_pool_size=connections, httpx_kwargs={"verify": trust})

    return Application.builder().token(token).updater(None).request(request(256)).get_updates_request(request(1))


def reread() -> None:
    """SIGHUP: the settings, without the token."""
    agent.load_settings(over=True)
    ui.read()
    PCS.names = os.environ.get("PCS", "")


def hooks(on_listen, on_start):
    """(on_listen, left) of the listener: what goes with listening, and once, when this PC first listens, what a start wakes."""
    async def listening(app, started: bool) -> None:
        app.bot_data["listening"] = True
        await on_listen(app, started)
        if started and not app.bot_data.get("woken"):
            await on_start(app)
            app.bot_data["woken"] = True

    def left(app) -> None:
        app.bot_data["listening"] = False
        panel.left(app)

    return listening, left


async def standing_by(app) -> None:
    """The menu button of the chat when the PC that has it has gone without a word (contracts 26.7)."""
    since = None
    while True:
        await asyncio.sleep(TICK)
        since = None if app.bot_data.get("listening") else await vpc_menu.while_gone(app, since, time.monotonic())


async def serve(app: Application, book, on_listen, on_start) -> None:
    wake = asyncio.Event()
    listening, left = hooks(on_listen, on_start)

    def again() -> None:                    # the agent is back: it is told the state of the bot anew
        app.bot_data["report"] = True

    beside = [asyncio.create_task(peerway.watch(peerway.on_message(app, PCS, wake), back=again)),
              asyncio.create_task(standing_by(app))]
    try:
        await listener.run(app, PCS, book=book, wake=wake, on_listen=listening, left=left, absent=pcs_ui.absent, tell=peerway.tell,
                           state=peerway.state, claims=peerway.claims, linked=peerway.linked, alive=FOLDER / "alive.json", reread=reread)
    finally:
        for task in beside:
            task.cancel()
        await asyncio.gather(*beside, return_exceptions=True)
        await asyncio.gather(*(peerway.bye(e) for e in PCS.all if e.name != PCS.me.name), return_exceptions=True)


def run(app: Application, on_listen, on_start) -> None:
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    books.BOOK = books.Book(FOLDER / "book.sqlite")
    PCS.keep_in(books.BOOK)
    asyncio.run(serve(app, books.BOOK, on_listen, on_start))
