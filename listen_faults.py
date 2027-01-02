"""What goes wrong for the listener: a webhook, 409, a token that no longer works, no network (contracts 26.2, rules 3 and 5).
A part of `listener.Listener`."""
from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlsplit

from telegram.error import Conflict, InvalidToken, NetworkError, RetryAfter, TelegramError, TimedOut

import board
from listen_tell import FOREIGN, WEBHOOK

log = logging.getLogger("claude-rc-bot")
HOLD = 30
AGAIN = 3               # seconds before a PC that is alone on its bot asks again after a 409
TOKEN_AGAIN = 600
FOREIGN_IN, FOREIGN_MANY = 600, 5


class Faults:
    async def guarded(self, step) -> None:
        """One step of the listener. Nothing that fails in it ends the service."""
        try:
            await step()
        except Conflict:
            await self.guarded(self.conflict)
        except InvalidToken:
            await self.bad_token()
        except RetryAfter as e:
            await asyncio.sleep(e.retry_after)
        except (TelegramError, OSError) as e:
            await self.failed(e)
        except Exception:  # noqa: BLE001 - a fault of the program itself: said in the log, and the listener goes on
            log.exception("the listener goes on after an error")
            await asyncio.sleep(self.look)

    async def hooked(self, url: str) -> None:
        host = urlsplit(url).hostname or "?"
        new = self.status != "webhook"
        self.stand_down()
        self.set_status("webhook", host)
        if new:
            log.error("a webhook is set on this bot: %s", host)
            await self.say(WEBHOOK.format(host=host))

    async def conflict(self) -> None:
        """409: somebody else asks with this token. A list from before does not count."""
        try:
            url = (await self.app.bot.get_webhook_info()).url
        except InvalidToken:
            raise
        except (TelegramError, OSError):        # the 409 counts all the same; a webhook is found with the next answer
            url = ""
        if url:
            await self.hooked(url)
            return
        at, came = board.telegram_time(), self.clock()
        read = await self.pcs.refresh(self.app.bot, self.owner, force=True)
        now = self.clock()
        log.warning("another listener asks Telegram with this token (409)")
        first = self.conflicted_at is None or now - self.conflicted_at >= 60
        self.conflicted_at = now
        if read and len(self.pcs.all) == 1 and first and self.listening:
            await self.count_foreign()      # the list names nobody else
            await asyncio.sleep(AGAIN)
            return
        self.hold_until = now + HOLD
        self.unclaimed.append((at, at - (came - self.began_at)))     # when the 409 came, and since when this PC had listened
        self.stand_down()

    async def settle(self) -> None:
        """After HOLD: was it one of this bot's PCs? An `l` of the list or of a peer says so."""
        times, self.unclaimed = self.unclaimed, []
        await self.pcs.refresh(self.app.bot, self.owner, force=True)
        said = [e.listened for e in self.pcs.all if e.id != self.pcs.me.id]
        said += (await self.claims() or []) if self.claims else []
        for at, began in times:
            # One of ours has to have taken the chat after this PC did. Else the one that had it a moment before answers for a stranger,
            # and every PC stands by while the stranger empties the queue (2 s: the `Date` of an answer counts whole seconds).
            claim = max((moment for moment in said if moment >= max(at - 60, began - 2)), default=None)
            if claim is None:
                await self.count_foreign()
            if claim is None or claim < began:      # a claim that only those 2 s give may be of the PC that had it a moment before
                # Else a foreign program would empty the queue and every PC would stand by. Under a refused list only a peer link can claim
                # a 409: only the first PC of the order takes the chat back, or two of his own would take turns for good.
                self.relisten = not self.stands_in() or self.position() == 0

    async def count_foreign(self) -> None:
        now = self.clock()
        self.foreign = [t for t in self.foreign if now - t < FOREIGN_IN] + [now]
        if len(self.foreign) < FOREIGN_MANY:
            return
        self.insist = True                      # the PC that counted the fifth goes on listening
        self.set_status("foreign")
        told = float(self.book.note("foreign_told") or 0)
        if board.telegram_time() - told >= 86400 and await self.say(FOREIGN.format(pc=self.pcs.me.name)):
            self.book.note("foreign_told", str(board.telegram_time()))

    def calm(self) -> None:
        """Ten minutes of listening without a 409 end `foreign`."""
        if self.insist and self.listening and self.clock() - self.conflicted_at >= FOREIGN_IN:
            self.insist = False
            if self.status == "foreign":
                self.set_status("ok")

    async def bad_token(self) -> None:
        if self.status != "token":
            log.error("Telegram does not take the token of this bot: enter a new one")
            self.stand_down()
            self.set_status("token")
        await self.pause(TOKEN_AGAIN)           # or until SIGHUP

    async def failed(self, error: Exception) -> None:
        now = self.clock()
        self.failures += 1
        self.failing_since = now if self.failing_since is None else self.failing_since
        if self.failures == 1 or not self.failures % 100:
            log.warning("Telegram does not answer (%s), %d in a row", type(error).__name__, self.failures)
        if self.listening and now - self.failing_since >= self.gone:
            self.lost_chat = True
            self.stand_down()
        if self.status not in ("token", "webhook"):
            self.set_status("waiting")
        # an error of the server (5xx) has no cause below it: ask more slowly. Without network the pause does not grow.
        server = isinstance(error, NetworkError) and not isinstance(error, TimedOut) and error.__cause__ is None
        await asyncio.sleep(min(30, 2 ** min(self.failures, 5)) if server and self.board_read else self.look)
