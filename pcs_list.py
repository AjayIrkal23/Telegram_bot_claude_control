"""`Entry` and `Pcs` (contracts 26.5): the PCs of this bot as this one knows them. `pcs.py` hands them on; the list itself is in `board.py`.

Without any answer of Telegram the last list is used, else this PC alone. While Telegram refuses the list as such, the names of `PCS` and the
PCs that this one knows as peers stand in, in the order of their names, which is the same on every PC.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
import time
from dataclasses import dataclass, replace

log = logging.getLogger("claude-rc-bot")
AGAIN = (3, 6)          # seconds after a write when the list is looked at again: two PCs may have written at once
FRESH = 60              # a `/start` reads the list at most this often


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    host: str
    system: str
    since: int
    shared: bool
    guard: bool
    build: str = ""
    token: str = ""         # the first four of sha256(token): another one means that PC still has the old token
    listened: int = 0       # when it last began to listen, in Telegram's time
    desktop: bool = True


def order(e: Entry) -> tuple:
    return e.since, e.id


class Pcs:
    def __init__(self, me: Entry, others=(), *, book=None, names: str = "", clock=time.monotonic):
        self.me, self.names, self.clock = me, names, clock
        self.all = sorted([me, *others], key=order)
        self.off = False        # this PC was taken off the list by another one
        self.set_up = me.since  # when the setup of this PC joined it: a list that stands in does not wipe it
        self.again: asyncio.Task | None = None
        self._read_at = float("-inf")
        self._notes: dict[str, str] = {}
        self.keep_in(book)

    def keep_in(self, book) -> None:
        """What was kept of the list is read. Without a book (a test, a program beside the bot) nothing outlives the process."""
        self.book = book
        if book and (saved := self._note("board")):
            import board
            self._take(board.entries(json.loads(saved)))
        self._mine(listened=int(self._note("listened") or 0))
        self.off = self._removed()

    def _removed(self) -> bool:
        """The mark that took this PC off is in the book, so it holds whatever the list says later; only a newer join ends it (27.8)."""
        return int(self._note("off") or 0) > self._joined()

    def _note(self, key: str, value: str | None = None) -> str | None:
        if self.book:
            return self.book.note(key, value)
        if value is not None:
            self._notes[key] = value
        return self._notes.get(key)

    def _mine(self, **change) -> None:
        old, self.me = self.me, replace(self.me, **change)
        self.all = [self.me if e is old or e.id == old.id else e for e in self.all]

    def _take(self, entries: list[Entry]) -> None:
        mine = next((e for e in entries if e.id == self.me.id), None)
        self.me = replace(self.me, since=mine.since) if mine else self.me
        self.all = sorted([self.me, *(e for e in entries if e.id != self.me.id)], key=order)

    def named(self, name: str) -> Entry | None:
        return next((e for e in self.all if e.name == name), None)

    def tagged(self, tag: str) -> Entry | None:
        """The PC that the data of a button names. Of two with one name it is the earlier one."""
        from views import tag as of
        return next((e for e in self.all if of(e.name) == tag), None)

    def loses(self) -> bool:
        """An earlier PC of this bot has the name of this one."""
        return self.named(self.me.name).id != self.me.id

    def _joined(self) -> int:
        return max(self.me.since, self.set_up, int(self._note("joined") or 0))

    async def refresh(self, bot, owner: int, force: bool = False) -> bool:
        """Reads the list and writes this PC into it when it is missing there. False: Telegram did not answer."""
        if not force and self.clock() - self._read_at < FRESH:
            return True
        import board
        if token := getattr(bot, "token", ""):
            self._mine(token=hashlib.sha256(token.encode()).hexdigest()[:4])
        try:
            if (rows := await board.raw(bot, owner)) is None:
                return False
            self._read_at = self.clock()
            await self._gone(rows, board)
            entries = board.entries(rows)
            if not self.off and not any(e.id == self.me.id for e in entries):
                self._mine(since=self._joined() or int(board.telegram_time()))       # not while off: that would be a join
            self._take(entries)
            self._note("joined", str(self.me.since))
            self._note("board", json.dumps(rows))
        except board.Refused:
            self._stand_in()
            return True
        try:
            if not self.off and board.differs(rows, self.me) and await board.write(bot, owner, self.me):
                self.again = asyncio.create_task(self._look_again(bot, owner))
        except board.Refused:
            if len(self.all) == 1:      # it cannot be written and holds nobody else; a list that names others stays
                self._stand_in()
        return True

    async def _look_again(self, bot, owner: int) -> None:
        """What it writes again it looks at again (three times at most): another's stale list may land after the second write too."""
        import board
        try:
            for _ in range(3):
                await asyncio.sleep(random.uniform(*AGAIN))
                if (rows := await board.raw(bot, owner)) is None:
                    return
                self._take(board.entries(rows))
                if self.off or not board.differs(rows, self.me) or not await board.write(bot, owner, self.me):
                    return
        except board.Refused:
            log.info("the list of the PCs is refused; the last one stays")

    async def _gone(self, rows: list[dict], board) -> None:
        """A mark in the list: a PC that was taken off is told to the app of this one, once; this PC itself does not write itself back."""
        marks, done = board.gone(rows), json.loads(self._note("forgot") or "[]")
        if self.me.id in marks:
            self._note("off", str(marks[self.me.id]))       # a mark ages out of the list after 30 days
        self.off = self._removed()
        there = {self.me.name, *(e.name for e in board.entries(rows))}
        for ident, at in marks.items():
            name = board.name_of(rows, ident)
            if ident == self.me.id or f"{ident}@{at}" in done or not name:
                continue
            # A PC of that name is there (set up again): the app takes a PC off by its name, so it would be that one.
            if name not in there:
                board.strike(name)
                import peerway
                if not await peerway.forget(name):
                    continue
            done.append(f"{ident}@{at}")
        self._note("forgot", json.dumps(done[-100:]))

    def _stand_in(self) -> None:
        peers = {}
        try:
            from vpc.common import pcs as common
            peers = {p.name: p for p in (*common.peers(), *common.others())}
        except Exception:  # noqa: BLE001 - no list of peers on this PC: the names of the settings alone
            pass
        names = [p.partition("=")[0].strip() for p in self.names.split(",") if p.strip()]
        struck = {*json.loads(self._note("struck") or "[]"), self.me.name}
        others = [Entry(f"s-{n}", n, getattr(peers.get(n), "host", ""), getattr(peers.get(n), "system", "linux"), 0,
                        bool(getattr(peers.get(n), "shared", False)), False) for n in dict.fromkeys([*names, *peers]) if n not in struck]
        self._mine(since=0)
        self.all = sorted([self.me, *others], key=lambda e: e.name)

    async def listened(self, bot, owner: int, at: float) -> None:
        """Writes when this PC began to listen: so the PC that got a 409 knows that it was one of them."""
        import board
        self._mine(listened=int(at))
        self._note("listened", str(int(at)))
        try:
            if not self.off and self._read_at > float("-inf"):
                await board.write(bot, owner, self.me)
        except board.Refused:
            pass
