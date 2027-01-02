"""A real listener with a real Application against `faketelegram.py`, for tests. No tests in here.

The numbers of contracts 26.2 are made small, in the same proportions, so that a test takes seconds.
"""
from __future__ import annotations

import asyncio

import pytest
from telegram import Update
from telegram.ext import Application, TypeHandler

import board
import book as books
import listen_faults
import listener
import pcs_list
import ui
from fakepcs import entry, listing, pcs
from faketelegram import FakeTelegram

TOKEN = "123456789:" + "T" * 35          # in the form of a token, and nobody's
LOOK, ABSENT, HOLD, GONE, SILENT = 0.1, 0.8, 0.6, 0.6, 4
BOARD = ("chat:1", "eo")


def quicken(monkeypatch) -> None:
    # READ: Telegram holds a repeated call with a short timeout for 3 s, so an answer may take that long
    for name, value in (("LOOK", LOOK), ("ABSENT", ABSENT), ("GONE", GONE), ("SILENT", SILENT), ("TICK", 0.1), ("POLL", 1), ("READ", 3)):
        monkeypatch.setattr(listener, name, value)
    for name, value in (("HOLD", HOLD), ("AGAIN", 0.1), ("TOKEN_AGAIN", 600)):
        monkeypatch.setattr(listen_faults, name, value)
    monkeypatch.setattr(pcs_list, "AGAIN", (0.05, 0.05))


def application(url: str, handle, token: str = TOKEN):
    app = (Application.builder().token(token).base_url(f"{url}/bot").updater(None).read_timeout(1).get_updates_read_timeout(1)
           .connect_timeout(1).pool_timeout(1).build())

    async def on(update: Update, _ctx) -> None:
        await handle(update)

    app.add_handler(TypeHandler(Update, on))
    return app


class Rig:
    """One PC: what reached its handlers (`done`), what was refused in the place of another (`absent`)."""

    def __init__(self, tg, found, folder, **hooks):
        self.tg, self.pcs, self.hooks = tg, found, hooks
        self.name = found.me.name
        self.book = books.Book(folder / f"{self.name}.sqlite")
        self.alive = folder / f"{self.name}-alive.json"
        self.done, self.absent, self.lefts, self.listened = [], [], 0, []
        self.listener = self.task = None

    async def handle(self, update) -> None:
        self.done.append(update.callback_query.data if update.callback_query else update.message.text)

    async def on_listen(self, _app, started: bool) -> None:
        self.listened.append(started)

    def left(self, _app) -> None:
        self.lefts += 1

    async def on_absent(self, _app, update, entry) -> None:
        self.absent.append((update.callback_query.data if update.callback_query else update.message.text, entry.name))

    def start(self) -> Rig:
        self.wake, self.stop = asyncio.Event(), asyncio.Event()
        app = application(self.tg.url, self.handle)
        self.listener = listener.Listener(app, self.pcs, book=self.book, wake=self.wake, on_listen=self.on_listen, left=self.left,
                                          absent=self.on_absent, alive=self.alive, **self.hooks)
        self.task = asyncio.create_task(self.listener.serve(self.stop))
        return self

    async def end(self) -> None:
        self.stop.set()
        await self.task

    async def kill(self) -> None:
        """As a crash: nothing is finished, nothing is said."""
        for task in [*self.listener.running]:
            task.cancel()
        self.task.cancel()
        await asyncio.wait({self.task})

    @property
    def listening(self) -> bool:
        return self.listener.listening


@pytest.fixture
def world(monkeypatch, tmp_path):
    """One owner, small numbers, and the folder for the books of the PCs."""
    monkeypatch.setattr(ui, "ALLOWED", {1})
    monkeypatch.delenv("PCS", raising=False)
    quicken(monkeypatch)
    return tmp_path


def run(test) -> None:
    async def go():
        async with FakeTelegram() as tg:
            tg.started.add(1)
            await test(tg)

    asyncio.run(go())


def two(me: str):
    return pcs(entry("girni", since=1), entry("mercy", since=2), me=me)


async def both(tg, folder):
    seed(tg, two("girni"))
    girni, mercy = Rig(tg, two("girni"), folder).start(), Rig(tg, two("mercy"), folder).start()
    await until(lambda: girni.listener.board_read and mercy.listener.board_read)
    return girni, mercy


async def looked(tg, times: int) -> None:
    """Returns right after so many PCs have looked."""
    seen = sum(m == "getwebhookinfo" for _, m, _ in tg.asked)
    await until(lambda: sum(m == "getwebhookinfo" for _, m, _ in tg.asked) >= seen + times)


async def alone(tg, folder, **hooks):
    rig = Rig(tg, pcs(entry("laptop")), folder, **hooks).start()
    await until(lambda: rig.listening)
    return rig


async def since(rig) -> float:
    """When this PC began to listen, in Telegram's time: the moment that rule 3 compares with the `l` of the other PCs. Never `time.time()`:
    Telegram's time comes from a `Date` in whole seconds, which a PC reads anew when it begins, so the two can be a second apart."""
    await until(lambda: not board.undated() and board._date[2] >= rig.listener.began_at, what="the Date that it reads when it begins")
    return board.telegram_time() - (rig.listener.clock() - rig.listener.began_at)


def seed(tg, found) -> None:
    """The list of these PCs stands on the bot already."""
    tg.commands[BOARD] = listing(found)


async def until(check, seconds: float = 8.0, what: str = "") -> None:
    end = asyncio.get_running_loop().time() + seconds
    while not check():
        assert asyncio.get_running_loop().time() < end, f"not within {seconds} s: {what}"
        await asyncio.sleep(0.02)
