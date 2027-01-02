"""What the listener does with one update: whose it is, written down, confirmed, started, refused or handed over (contracts 26.2, 26.3).
A part of `listener.Listener`."""
from __future__ import annotations

import asyncio
import logging

from telegram import Update
from telegram.error import NetworkError, RetryAfter

import board
import panel
import tasks
import views
import whose
from listen_tell import MOVED, NO_CODE, SECRET

log = logging.getLogger("claude-rc-bot")
OLD_AGE = 300       # seconds before Telegram's time from which a command, a word or a file is not carried out
AGAIN = 1           # seconds between two tries to confirm


class Takes:
    def lock_target(self, update: Update):
        """The other PC that the button under a message names: `vpc:lock:<tag>`."""
        query = update.callback_query
        parts = (query.data or "").split(":") if query and whose.allowed(update) else []
        entry = self.pcs.tagged(parts[2]) if parts[:2] == ["vpc", "lock"] and len(parts) > 2 else None
        return None if entry is None or entry.id == self.pcs.me.id else entry

    def is_lock(self, update: Update) -> bool:
        query = update.callback_query
        return whose.allowed(update) and (whose.command(update) == "lock" or bool(query and (query.data or "").startswith("vpc:lock:")))

    async def sort(self, update: Update) -> tuple:
        """("mine" | "nobody" | "other" | "setup", the entry of the other PC)."""
        me, ident = self.pcs.me, update.update_id
        if ident in self.setups:
            return "nobody", None
        if self.is_lock(update):
            parts = (update.callback_query.data.split(":") if update.callback_query else [])
            if len(parts) > 2 and self.pcs.tagged(parts[2]) is None:      # a PC may have joined a moment ago
                await self.pcs.refresh(self.app.bot, self.owner, force=True)
            if len(parts) > 2 and self.pcs.tagged(parts[2]) == me:
                return "mine", None
            app_pc = next((e for e in self.pcs.all if e.host), None)
            if not parts and not me.host and app_pc and app_pc.id != me.id:       # `/lock` for the first PC that has the app
                return "other", app_pc
            return "nobody", None
        guard = next((views.tag(e.name) for e in self.pcs.all if e.guard), None)
        owner = whose.whose(update, guard)
        if owner is None:
            return "nobody", None
        if owner == "setup":
            return ("mine" if whose.nonce(update) == self.book.note("setup_nonce") else "setup"), None
        if (entry := self.pcs.tagged(owner)) is None:       # a PC may have joined a moment ago
            await self.pcs.refresh(self.app.bot, self.owner, force=True)
            entry = self.pcs.tagged(owner)
        if entry is None:
            return "nobody", None
        return ("mine" if entry.id == me.id else "other"), entry

    def silent(self, entry) -> bool:
        until, listened = self.quiet_pcs.get(entry.id, (0, 0))
        return self.clock() < until and entry.listened <= listened

    def of_panel(self, chat: int | None, field: str):
        """`message` or `login` of the panel of a chat: from the memory, else as it was saved."""
        kept = self.app.chat_data.get(chat, {}).get("panel")
        return getattr(kept, field) if kept else panel._saved().get(str(chat), {}).get(field)

    async def take(self, update: Update) -> bool:
        """One update while listening. False: the rest of the batch is not for this PC now."""
        ident = update.update_id
        chat = update.effective_chat.id if update.effective_chat else None
        if self.book.known(ident):
            self.offset = ident + 1
            return True
        if (member := update.my_chat_member) and member.chat.type != "private" and member.new_chat_member.status in ("member", "administrator"):
            self.spawn(self.app.bot.leave_chat(member.chat.id))
        kind, entry = await self.sort(update)
        if whose.command(update) == "start" and whose.allowed(update):
            self.quiet_pcs.clear()
            self.spawn(self.pcs.refresh(self.app.bot, self.owner))
        if kind == "nobody" and (target := self.lock_target(update)):
            if self.book.begin(ident, "Lock", chat):
                self.start(update)
            if not (self.tell and await self.tell(target, ident, self.of_panel(self.owner, "message"))):
                self.lent.add(ident)            # that PC locks itself when it takes the chat
                await self.hand_over(ident, target)
                return False
            self.offset = ident + 1
            return True
        if kind in ("mine", "nobody"):
            if not await self.refused_here(update, chat):
                what = whose.changes(update, bool(self.of_panel(chat, "login"))) if whose.allowed(update) else None
                if kind == "nobody" and what:
                    if not await self.confirm_then_start(update, what, chat):
                        return False
                elif self.book.begin(ident, what, chat):
                    self.start(update)
            self.offset = ident + 1
            return True
        data = update.callback_query.data if update.callback_query else ""
        if kind == "other" and self.silent(entry) and not data.startswith(("vpc:", "xr:")):
            await self.in_place(update, kind, entry)
            return True
        await self.updates(ident, 0, 1)         # confirms only what came before it
        await self.hand_over(ident, entry)
        return False

    async def hand_over(self, ident: int, entry) -> None:
        """This PC stands by: the request is for another one, or for an installer."""
        if ident in self.lent:
            await self.updates(ident, 0, 1)
        if entry is not None and self.tell:
            await self.tell(entry, ident, self.of_panel(self.owner, "message"))
        self.first, self.first_at = ident, self.clock()
        self.stand_down()
        self.handed =(self.clock(), board.telegram_time())     # rule 2: one of the list has to take the chat now
        if len(self.pcs.all) == 1:              # so that the setup of a new PC sees its `/start setup-…`
            self.quiet_until = self.clock() + self.absent_after

    async def in_place(self, update: Update, kind: str, entry) -> None:
        """Taken in the place of a PC that does not answer: confirmed first, then answered, never carried out."""
        ident = update.update_id
        if kind == "setup":                     # answered as a plain /start
            self.setups.add(ident)
            return
        chat = update.effective_chat.id if update.effective_chat else None
        if self.book.begin(ident, None, chat):
            self.book.end(ident)
            self.quiet_pcs[entry.id] = (self.clock() + self.silent_for, entry.listened)
            self.refusals[ident] = (update, entry)          # shown when Telegram holds it no longer, also after a lost line
            self.keep_refusal(ident, update, entry)
            await self.updates(ident + 1, 0, 1)
            self.offset = ident + 1

    async def confirm_then_start(self, update: Update, what: str, chat: int | None) -> bool:
        """A request of nobody that changes something starts only after Telegram has answered the confirming: so it is done once."""
        ident = update.update_id
        if not self.book.confirming(ident, what, chat):
            return True
        first, again, self.confirming_now = self.clock(), False, ident
        try:
            while self.clock() - first <= self.gone:
                try:
                    # a try that follows a lost answer looks first: gone from the queue, another PC or the first try has confirmed it
                    if again and not any(u.update_id == ident for u in await self.updates(ident, 0, 1)):
                        break
                    await self.updates(ident + 1, 0, 1)
                    if self.clock() - first > self.gone:
                        break
                    self.book.confirmed(ident)
                    self.start(update)
                    return True
                except RetryAfter as e:
                    await asyncio.sleep(e.retry_after)
                except NetworkError:
                    again = True
                    await asyncio.sleep(AGAIN)
        finally:
            self.confirming_now = None
        return False                            # `tell_due` says "not certain" when Telegram answers again

    async def refused_here(self, update: Update, chat: int | None) -> bool:
        """What is not carried out: a secret, a stray login code, a tap or a message that waited while no PC was on."""
        if not whose.allowed(update):
            return False
        message, query, say = update.message, update.callback_query, None
        if whose.secret(update):
            self.spawn(self.app.bot.delete_message(chat, message.message_id))
            say = SECRET
        elif whose.code_word(update) and not self.of_panel(chat, "login"):
            say = NO_CODE
        elif query and update.update_id in self.old and whose.changes(update) and not query.data.startswith("vpc:"):
            say = ""
            self.spawn(self.answer_old(query.id, chat))
        elif (message and message.text and whose.command(update) not in ("start", "lock") and
              board.telegram_time() - message.date.timestamp() > OLD_AGE):
            say = ""
            self.old_words.append(f"/{whose.command(update)}" if whose.command(update) else f"“{views.cut(message.text, 40)}”")
        if say is None:
            return False
        if self.book.begin(update.update_id, None, chat):
            self.book.end(update.update_id)
            if say:
                self.spawn(self.owe(say, chat))
        return True

    def start(self, update: Update) -> None:
        task = asyncio.create_task(self.work(update))
        self.running.add(task)
        task.add_done_callback(self.running.discard)

    async def work(self, update: Update) -> None:
        """The row ends when the handler has returned and the work that it started with counts=True is done."""
        held: list = []
        tasks.COUNTING.set(held)
        try:
            await self.app.process_update(update)
        except Exception:  # noqa: BLE001 - it has ended, however it ended
            log.exception("update %s failed", update.update_id)
        while pending := [t for t in held if not t.done()]:
            await asyncio.wait(pending)
        self.book.end(update.update_id)

    async def take_standing(self, update: Update) -> None:
        """Rule 1: the first request that waits while this PC stands by."""
        ident = update.update_id
        if self.book.known(ident) and ident not in self.lent and ident not in self.locked:
            await self.updates(ident + 1, 0, 1)
            return
        kind, entry = await self.sort(update)
        if self.is_lock(update) and kind != "other" and ident not in self.lent and self.book.begin(ident, "Lock", self.owner):
            self.locked.add(ident)              # a lock never waits: it runs at once, and whoever takes the chat confirms it
            self.start(update)
            # the PC in the button has not looked yet: it is told, or the button stays long enough for it to see it
            if (target := self.lock_target(update)) and not (self.tell and await self.tell(target, ident, self.of_panel(self.owner, "message"))):
                self.lent.add(ident)
        if kind == "mine":
            await self.begin()
            return
        now = self.clock()
        if self.first != ident:
            self.first, self.first_at = ident, now
        wait = (self.look if kind == "nobody" else self.absent_after) + self.look * self.position()
        self.due = max(self.first_at + (self.absent_after if ident in self.lent else wait), self.hold_until)
        if now < self.due:
            return
        if kind == "other":
            await self.begin()
            await self.in_place(update, kind, entry)
            return
        if kind == "setup":
            await self.in_place(update, kind, entry)
        elif ident not in self.lent:
            await self.moved()
        await self.begin()

    async def moved(self) -> None:
        """Rule 8: the chat goes to this PC although another had it last and has not given it up."""
        await self.pcs.refresh(self.app.bot, self.owner, force=True)     # who had it last stands in the list, not in the memory
        others = [e for e in self.pcs.all if e.id != self.pcs.me.id and e.listened > self.pcs.me.listened]
        if others and (last := max(others, key=lambda e: e.listened)).name not in self.byes:
            self.spawn(self.owe(MOVED.format(name=last.name)))
