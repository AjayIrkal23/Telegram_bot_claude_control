"""A PC that stands by: it looks without taking anything, and takes the chat when it is its turn (contracts 26.2, rules 1 and 2).
A part of `listener.Listener`; what it does with the request that it looks at is in `listen_take.py`."""
from __future__ import annotations

import random

from telegram.error import NetworkError

RETAKE = 60             # seconds after a hand-over in which a PC of the list has to have taken the chat
MANY = 3                # from this many PCs on, one answer with something pending may be the listener's own moment
SOON = .4               # seconds to the second of the two answers of rule 1: a whole LOOK would make a tap wait that much longer


class Stands:
    def stands_in(self) -> bool:
        """Telegram refuses the list and names stand in (`s-…`): no `l` of another PC is seen, and none can be written."""
        return any(e.id.startswith("s-") for e in self.pcs.all)

    async def alone(self) -> bool:
        """Alone on a list that was just read; or this PC had the chat before its line broke and none has listened since."""
        if len(self.pcs.all) > 1 and not self.lost_chat:
            return False
        if not await self.pcs.refresh(self.app.bot, self.owner, force=True):
            return False
        newer = any(e.listened > self.pcs.me.listened for e in self.pcs.all if e.id != self.pcs.me.id)
        self.lost_chat = self.lost_chat and not newer
        return len(self.pcs.all) == 1 or self.lost_chat

    async def nobody_took(self) -> bool:
        """Rule 2, somebody always listens: this PC handed the chat over, and no PC of the list has begun to listen since. What it handed
        over was taken by a program that is none of them."""
        if not self.handed or self.clock() - self.handed[0] < RETAKE:
            return False
        if not await self.pcs.refresh(self.app.bot, self.owner, force=True):
            return False                                        # tried again with the next look
        at, self.handed = self.handed[1], None
        # Under a refused list this hand-over is dropped, not judged later: who took it could not write its `l`.
        return not self.stands_in() and not any(e.listened >= at - 2 for e in self.pcs.all if e.id != self.pcs.me.id)  # 2 s: whole seconds

    async def stand_by(self) -> None:
        woken = False
        if self.board_read:
            nap = self.looked_at + self.look * random.uniform(.8, 1.2) - self.clock()   # that often, however slow the line is
            if self.first is not None and self.due > self.clock():     # something waits: look again when this PC's turn comes
                nap = min(nap, self.due - self.clock())
            if self.seen == 1 and len(self.pcs.all) >= MANY:
                nap = min(nap, SOON)
            woken = await self.pause(max(0, nap))
        self.heard()
        if not self.board_read:
            self.board_read = await self.pcs.refresh(self.app.bot, self.owner, force=True)
            self.board_at = self.clock()
            if not self.board_read:
                raise NetworkError("the list of the PCs was not read") from OSError()
        self.looked_at = self.clock()
        info = await self.app.bot.get_webhook_info()
        self.good()
        if info.url:
            await self.hooked(info.url)
            return
        if self.status == "webhook":
            self.set_status("ok")
        if self.pcs.off:        # taken off the list: no turn at the bot until a setup has joined it again (27.8)
            return
        if self.unclaimed and self.clock() >= self.hold_until:
            await self.settle()
        self.seen = self.seen + 1 if info.pending_update_count else 0
        if not info.pending_update_count:
            self.first, self.stale = None, False
            self.answer_refusals(float("inf"))
            if self.clock() >= self.hold_until and (self.relisten or self.insist or await self.alone() or await self.nobody_took()):
                await self.begin()
        elif self.clock() >= self.quiet_until and (woken or self.seen > 1 or len(self.pcs.all) < MANY):
            # Rule 1: a look can end the long poll of the PC that listens, which needs a moment to confirm what it has just been given.
            found = await self.updates(None, 0, 100 if self.stale else 1)
            self.mark_old(found)
            if found:
                await self.take_standing(found[0])
