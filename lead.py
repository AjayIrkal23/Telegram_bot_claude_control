"""Which PC listens to Telegram. A bot has one listener: when two ask, Telegram ends the older request with `Conflict`.

The first PC of PCS leads: it always listens, and every BEAT seconds it touches a file on the others through ssh. Another PC listens only while
that file is older than SILENT seconds. So it answers /start when the first one is switched off, and it needs no access to the first one.
Of what he sends while nobody listens, the first PC keeps the files and drops the rest.
"""
from __future__ import annotations

import asyncio
import logging
import signal
import time
from pathlib import Path

from telegram.error import Conflict, TelegramError
from telegram.ext import Application

from pcs import Pc

log = logging.getLogger("claude-rc-bot")
BEAT, CHECK, SILENT = 10, 3, 35
STEP_BACK = 300  # the leader is alive after all, only the way between the two PCs is broken: leave Telegram to it for a while
MARK = ".cache/claude-rc-bot.lead"  # below the home folder


async def beat(pcs: list[Pc]) -> list[str]:
    """Tells the other PCs that this one listens. The names of those that heard it."""
    others = [pc for pc in pcs if not pc.here]
    results = await asyncio.gather(*(pc.shell(f"mkdir -p ~/.cache && touch ~/{MARK}", 8) for pc in others), return_exceptions=True)
    return [pc.name for pc, r in zip(others, results) if not isinstance(r, BaseException)]


def silent_for() -> float:
    """Seconds since the leader was last heard on this PC."""
    try:
        return time.time() - (Path.home() / MARK).stat().st_mtime
    except OSError:
        return float("inf")


class Listener:
    """Starts and stops the listening of `app`, by the role of this PC."""

    def __init__(self, app: Application, pcs: list[Pc]):
        self.app, self.pcs, self.leads = app, pcs, pcs[0].here
        self.hold = 0.0                         # a PC that stands by does not listen before this moment
        self.heard: list[str] | None = None     # who heard the last beat
        self.read: int | None = None            # up to where the leader has read what was sent while nobody listened

    def on_error(self, error: TelegramError) -> None:
        if isinstance(error, Conflict) and not self.leads:
            self.hold = time.monotonic() + STEP_BACK
        log.warning("listening: %s", error)

    async def wanted(self) -> bool:
        if not self.leads:
            return silent_for() > SILENT and time.monotonic() >= self.hold
        heard = await beat(self.pcs)
        if heard != self.heard:
            log.info("online besides this PC: %s", ", ".join(heard) or "none")
            if heard and self.heard is None:  # first beat after a start: one of them may be listening
                await asyncio.sleep(CHECK + 1)
            self.heard = heard
        return True

    async def keep_files(self) -> bool:
        """What was sent while nobody listened, for the leader: his files go on to the handlers, the rest is dropped (an old Stop tap must not be
        carried out now). False: Telegram did not hand all of it over, because of a lost line or because the other PC still listens."""
        try:
            while updates := await self.app.bot.get_updates(offset=self.read, timeout=0):
                self.read = updates[-1].update_id + 1
                for update in updates:
                    if update.message and not update.message.text:
                        self.app.update_queue.put_nowait(update)
        except TelegramError as e:
            log.warning("what was sent meanwhile was not read yet: %s", e)
            return False
        return True

    async def step(self) -> None:
        listen = await self.wanted()
        if listen == self.app.updater.running:
            return
        if listen and self.leads and not await self.keep_files():
            return                              # again with the next beat: to listen now would mean to lose his files or to carry out old taps
        log.info("%s listening to Telegram", "start" if listen else "stop")
        if listen:
            # nothing is dropped here: the leader has just read it, and a PC that takes over answers it (his /start)
            await self.app.updater.start_polling(drop_pending_updates=False, error_callback=self.on_error)
        else:
            await self.app.updater.stop()


async def run(app: Application, pcs: list[Pc]) -> None:
    done = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, done.set)
    listener = Listener(app, pcs)
    await app.initialize()
    if app.post_init:  # python-telegram-bot runs it only in run_polling(), which this bot does not use
        await app.post_init(app)
    await app.start()
    try:
        while not done.is_set():
            await listener.step()
            try:
                await asyncio.wait_for(done.wait(), BEAT if listener.leads else CHECK)
            except asyncio.TimeoutError:
                pass
    finally:
        if app.updater.running:
            await app.updater.stop()
        await app.stop()
        await app.shutdown()
