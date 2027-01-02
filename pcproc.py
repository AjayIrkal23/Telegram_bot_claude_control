"""One PC of `test_two_pcs.py` as a process of its own: the real listener against the faketelegram of the test. No tests in here.

    python pcproc.py '{"url": …, "me": …, "rank": …, "folder": …, "links": [[from, to], …]}'    ("pause" before each getUpdates, "absent")

What reaches its handlers goes into `<folder>/<name>.log`. A request whose data ends in `slow` takes a second; one that ends in `die` kills the
process inside the action, and one that ends in `early` between the book and the action.
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
from pathlib import Path

import pytest

import book as books
import listener
import ui
from fakepcs import entry
from listenrig import application, quicken
from pcs_list import Pcs


def main(setup: dict) -> None:
    ui.ALLOWED = {1}
    quicken(pytest.MonkeyPatch())
    listener.ABSENT = setup.get("absent", listener.ABSENT)
    name, folder = setup["me"], Path(setup["folder"])
    file = setup.get("file", name)

    def write(*words) -> None:
        with (folder / f"{file}.log").open("a") as log:
            log.write(" ".join(words) + "\n")

    def data_of(update) -> str:
        return update.callback_query.data if update.callback_query else update.message.text

    def die() -> None:
        os.kill(os.getpid(), signal.SIGKILL)

    async def handle(update) -> None:
        data = data_of(update)
        if data.endswith("early"):
            die()
        write("done", data)
        if data.endswith("die"):
            die()
        await asyncio.sleep(1 if data.endswith("slow") else 0)
        write("ended", data)

    async def on_listen(_app, _started) -> None:
        write("listening")

    def left(_app) -> None:
        (folder / f"{file}.pid").write_text(str(os.getpid()))        # from here on SIGHUP wakes it

    async def absent(_app, update, other) -> None:
        write("absent", data_of(update), other.name)

    async def tell(other, _ident, _panel) -> bool:
        if [name, other.name] not in setup["links"]:
            return False
        try:
            os.kill(int((folder / f"{other.name}.pid").read_text()), signal.SIGHUP)
        except (OSError, ValueError):
            return False
        return True

    real = listener.Listener.updates

    async def updates(self, *args, **kwargs):
        await asyncio.sleep(setup.get("pause", 0))       # so that an action which has begun runs before the confirming is sent
        return await real(self, *args, **kwargs)

    listener.Listener.updates = updates

    async def run() -> None:
        me = entry(name, id=setup.get("id") or f"{setup['rank']:08x}", since=setup["rank"] + 1)
        kept = books.Book(folder / f"{file}.sqlite")
        await listener.run(application(setup["url"], handle), Pcs(me, book=kept), book=kept, wake=asyncio.Event(), on_listen=on_listen,
                           left=left, absent=absent, tell=tell)

    asyncio.run(run())


if __name__ == "__main__":
    main(json.loads(sys.argv[1]))
