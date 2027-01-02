"""The one listener of a PC on its bot (contracts 26.2): Telegram hands each update to one listener, so the PCs of a bot take turns. No PC
gives another one an order. What happens with one update is in `listen_take.py`, what a PC that stands by does in `listen_stand.py`, what
goes wrong in `listen_faults.py`, what is said in `listen_tell.py`.
"""
from __future__ import annotations

import asyncio
import logging
import signal
from contextlib import suppress

import board
import ui
from listen_faults import Faults
from listen_stand import Stands
from listen_take import Takes
from listen_tell import Tells, scrub_log
from marks import boottime

log = logging.getLogger("claude-rc-bot")
LOOK, ABSENT, GONE, SILENT = 4, 10, 10, 120      # contracts 26.2; HOLD is in listen_faults.py
POLL, READ = 50, 10     # seconds that getUpdates waits, and how long its answer may take on top
OLD_AFTER = 60          # without an answer for this long, the buttons that wait are old
TICK = 5                # how often the jobs beside the listening are looked at
EVERY = 60              # the list is read and the state told this often: a PC that was taken off has to know it soon (27.8)
FINISH = 10             # seconds that a stop gives what is running
ALLOWED_UPDATES = ["message", "callback_query", "my_chat_member"]


class Listener(Takes, Stands, Faults, Tells):
    owner = property(lambda self: ui.owner())

    def __init__(self, app, pcs, *, book, wake, on_listen, left, absent, tell=None, state=None, claims=None, linked=None, alive=None,
                 clock=boottime):
        self.app, self.pcs, self.book, self.wake, self.clock = app, pcs, book, wake, clock
        self.on_listen, self.left, self.absent, self.tell, self.state, self.claims, self.linked, self.alive_path = (
            on_listen, left, absent, tell, state, claims, linked, alive)
        self.look,self.absent_after, self.gone, self.silent_for = LOOK, ABSENT, GONE, SILENT
        self.listening, self.lost_chat, self.relisten, self.insist, self.board_read, self.initialised = False, False, False, False, False, False
        self.offset = self.first = self.failing_since = self.confirming_now = self.conflicted_at = self.handed = self.blind_since = None
        self.seen = 0               # looks in a row with something pending
        self.first_at = self.due = self.hold_until = self.quiet_until = self.began_at = self.told_at = self.board_at = self.dated_at = 0.0
        self.alive_at, self.looked_at, self.failures, self.last_good = float("-inf"), 0.0, 0, clock()
        self.status, self.webhook, self.stale = "waiting", "", True
        self.old, self.setups, self.lent, self.locked, self.byes = set(), set(), set(), set(), set()
        self.quiet_pcs, self.refusals = {}, {}
        self.unclaimed, self.foreign, self.old_words, self.broken, self.unsaid = [], [], [], [], []
        self.running, self.beside = set(), set()
        self.telling: asyncio.Task | None = None

    async def updates(self, offset, timeout: int, limit: int = 100) -> list:
        found = await self.app.bot.get_updates(offset=offset, limit=limit, timeout=timeout, read_timeout=READ, allowed_updates=ALLOWED_UPDATES)
        self.good()
        self.answer_refusals(found[0].update_id if found else float("inf"))
        return found

    def good(self) -> None:
        """Telegram has answered."""
        now = self.clock()
        if now - self.last_good > OLD_AFTER:
            self.stale = True
        self.last_good, self.failing_since, self.failures = now, None, 0
        if self.status in ("waiting", "token"):
            self.set_status("foreign" if self.insist else "ok")      # a break of the line does not end `foreign`
        self.alive()

    def mark_old(self, found: list) -> None:
        if self.stale:
            self.old |= {u.update_id for u in found if u.callback_query}
            self.stale = False

    async def pause(self, seconds: float) -> bool:
        """True: something woke it, such as a word of a peer."""
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self.wake.wait(), seconds)
        woken = self.wake.is_set()
        self.wake.clear()
        return woken

    # --- listening and standing by ---

    def position(self) -> int:
        return [e.id for e in self.pcs.all].index(self.pcs.me.id)

    async def begin(self) -> None:
        if self.pcs.off:        # 27.8
            return
        self.listening, self.lost_chat, self.relisten = True, False, False
        self.offset, self.began_at, self.first, self.handed = None, self.clock(), None, None
        log.info("listening to Telegram")
        if board.undated():                 # without it, what is old cannot be told from this PC's clock
            await self.read_date()
        else:
            self.spawn(self.read_date())
        self.run_on_listen(True)
        self.spawn(self.note_listened(self.began_at))
        self.report()
        self.alive(changed=True)

    async def note_listened(self, began: float) -> None:
        """5 s after it began, into the list: so the PC that got a 409 knows that one of its own took the chat."""
        await asyncio.sleep(5)
        if self.began_at == began:      # also when it has given the chat up already: else a 409 of that time is claimed by nobody
            await self.pcs.listened(self.app.bot, self.owner, board.telegram_time() - (self.clock() - began))   # when it began
            self.report()               # the agent puts it into the card of this PC: the others claim a 409 by it

    def stand_down(self) -> None:
        """A PC that stands by draws nothing: `left` ends what its panels still wait for."""
        was, self.listening, self.offset, self.handed = self.listening, False, None, None
        if was:     # rule 1 counts anew, a beat later: after a hand-over or a 409 somebody else is just asking Telegram
            self.seen, self.looked_at = 0, self.clock()
        self.left(self.app)
        if was:
            log.info("standing by")
            self.report()
            self.alive(changed=True)

    def run_on_listen(self, started: bool) -> None:
        """Beside the listening, never twice at once."""
        self.told_at = self.clock()
        if self.telling and not self.telling.done():
            if not started:
                return
            self.telling.cancel()
        self.telling = asyncio.create_task(self.on_listen(self.app, started))
        self.telling.add_done_callback(lambda t: t.cancelled() or t.exception() and log.error("on_listen failed: %r", t.exception()))

    async def listen(self) -> None:
        if self.pcs.off:        # taken off the list (27.8): what it has done is confirmed, so that no other PC does it again
            if self.offset is not None:
                await self.updates(self.offset, 0, 1)
            self.stand_down()
            return
        named = len(self.old_words)
        found = await self.updates(self.offset, 0 if self.stale or self.failing_since or named else POLL)
        self.mark_old(found)
        for update in found:
            if self.pcs.off or not await self.take(update):
                break
        if len(self.old_words) == named:        # Telegram may hand over one at a time: all old ones are named in one answer
            self.name_old()

    # --- the whole ---

    async def start_app(self) -> None:
        await self.app.initialize()
        if self.app.post_init:      # python-telegram-bot runs it only in run_polling(), which this bot does not use
            await self.app.post_init(self.app)
        await self.app.start()
        self.initialised = True
        await self.read_date()

    async def main(self) -> None:
        self.broken = self.book.broken()        # before this run begins anything
        self.left(self.app)
        while not self.initialised:
            await self.guarded(self.start_app)
        self.load_refusals()
        while True:
            await self.guarded(self.listen if self.listening else self.stand_by)

    async def chores(self) -> None:
        while True:
            await asyncio.sleep(TICK)
            if not self.initialised:
                continue
            try:
                now = self.clock()
                if self.listening and now - self.told_at >= 10:
                    self.run_on_listen(False)
                if self.listening and now - self.dated_at >= 3600:
                    await self.read_date()
                self.calm()
                if self.board_read and now - self.board_at >= EVERY:
                    self.board_at = now
                    await self.pcs.refresh(self.app.bot, self.owner, force=True)
                    self.report()
                if self.app.bot_data.pop("report", False):
                    self.report()
                await self.tell_due()
                await self.tell_board()
                await self.tell_blind()
            except Exception:  # noqa: BLE001 - tried again with the next tick
                log.exception("a job beside the listening failed")

    async def serve(self, stop: asyncio.Event) -> None:
        jobs = [asyncio.create_task(self.main()), asyncio.create_task(self.chores())]
        waiting = asyncio.ensure_future(stop.wait())
        try:
            await asyncio.wait({waiting, jobs[0]}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for job in [waiting, *self.beside, self.telling, self.pcs.again]:
                if job:
                    job.cancel()
            going = set(jobs)
            while going:            # under Python 3.10 a library can swallow a cancel that meets its own deadline: asked again
                for job in going:
                    job.cancel()
                _, going = await asyncio.wait(going, timeout=1)
            if self.running:                    # a moment to end; what does not stays `begun` and is told after the start
                _, left = await asyncio.wait(self.running, timeout=FINISH)
                for task in left:
                    task.cancel()
            if self.initialised:
                await self.app.stop()
                await self.app.shutdown()


async def run(app, pcs, *, book, wake: asyncio.Event, on_listen, left, absent, tell=None, state=None, claims=None, linked=None,
              alive=None, clock=boottime, reread=None) -> None:
    """Runs the bot until SIGTERM or SIGINT. SIGHUP reads the settings anew (`reread`) and makes it look at once."""
    stop, loop = asyncio.Event(), asyncio.get_running_loop()
    signals = {signal.SIGTERM: stop.set, signal.SIGINT: stop.set, signal.SIGHUP: lambda: (reread and reread(), wake.set())}
    with suppress(NotImplementedError, RuntimeError, ValueError):       # not the main thread, or not this system
        for number, what in signals.items():
            loop.add_signal_handler(number, what)
    unscrub = scrub_log(getattr(app.bot, "token", ""))
    try:
        await Listener(app, pcs, book=book, wake=wake, on_listen=on_listen, left=left, absent=absent, tell=tell, state=state,
                       claims=claims, linked=linked, alive=alive, clock=clock).serve(stop)
    finally:
        unscrub()
        with suppress(NotImplementedError, RuntimeError, ValueError):
            for number in signals:
                loop.remove_signal_handler(number)
