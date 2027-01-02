"""Messages in his chat (contracts 16): only what he has to know or answer. Each one is kept until Telegram has it
(chatkept.py); the question about a browser changes in place and ends with this process, so it has a worker of its own.
A phone that takes notifications hears of it first, and the chat then makes no sound (contracts 19). The phones have a
worker too, so that a chat that does not answer holds none of them up."""
import asyncio
import html
import time
from pathlib import Path
from urllib.parse import quote

from vpc.common.protocol import VpcError

from .audit import journal
from .botapi import BotApi
from .chatkept import Kept
from .sayings import Sayings, _button, at_the_pc, tag

WAITING_MAX, AN_HOUR, SOUNDS_A_DAY, PUSH_MAX = 50, 20, 3, 5
BOT_UNIT = Path("/etc/systemd/system/claude-rc-bot.service")    # the bot's, ours and the one of before (28.6)


class Notices(Sayings):
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.bot_unit = None if core.config.test else BOT_UNIT      # a test gives one of its own
        self.api = BotApi(core.config)
        self._queue: asyncio.Queue = asyncio.Queue(WAITING_MAX)
        self._phones: asyncio.Queue = asyncio.Queue(WAITING_MAX)
        self._asked: dict[int, dict] = {}       # owner -> the box of the question that is open
        self._times: dict[str, list[float]] = {}
        self.kept = Kept(self)

    # what is said

    def _keys(self, *first: dict) -> dict:
        mark = tag(self.config.pc)
        rows = [[one] for one in first]             # one in a row: a phone cuts two long labels side by side
        return {"inline_keyboard": [*rows, [_button("OK", "k"), _button("Lock everything", f"vpc:lock:{mark}")]]}

    def _text(self, text: str) -> str:
        return f"<b>{html.escape(self.config.pc)}</b>\n{html.escape(text)}"

    def say(self, text: str, silent: bool = False, *first: dict, push: tuple[str, str, str] | None = None) -> None:
        """One message with OK and Lock everything. text is plain: names of strangers in it stay text.
        push: (kind, view, tag) of the notification that goes to his phones before it."""
        told = self._push(text, silent, *push) if push else {}
        for owner in self.config.owner_ids:
            self._put("sendMessage", {"chat_id": owner, "text": self._text(text[:1000]), "parse_mode": "HTML",
                                      "protect_content": True, "disable_notification": silent,
                                      "reply_markup": self._keys(*first)}, told=told)

    def _enough(self, what: str) -> None:
        """At most twenty an hour of what the agent hands in."""
        now = self.clock.now()
        times = [t for t in self._times.get(what, []) if now - t < 3600]
        if len(times) >= AN_HOUR:
            raise VpcError("busy", "Twenty notifications an hour are enough.")
        self._times[what] = [*times, now]

    def forward(self, app: str, title: str, body: str, chat: bool) -> None:
        """A notification of the desktop: to the phones that want it, and to the chat when none has taken it."""
        self._enough("forward")
        text = "\n".join(part for part in (f"{app[:60]}: {title[:120]}", body[:500]) if part)
        if chat:
            self.say(text, silent=True, push=("forward", "screen", ""))
        else:
            self._push(text, True, "forward", "screen", "")

    def watched(self, kind: str, text: str, view: str, mark: str, silent: bool) -> dict:
        """What the agent has seen (a job, a disk, another PC, a token of the bot that failed): for the phones only."""
        self._enough("notice")
        return self._push(text, silent, "access" if kind == "bot" else kind, view, mark)   # 26.7: to who wants `access`

    def locked(self, host: str) -> None:
        """A shared PC has locked this one. Its name comes from our list, never from the agent."""
        if host not in self.core.peers.all:
            raise VpcError("not_found", "That PC is not on the list.")
        self._enough("notice")
        self.locked_by(self.core.peers.all[host]["name"])

    # the question about a browser: one message that changes in place

    def over(self, delete: bool = True) -> None:
        """The question has its answer or its end. delete: its message goes; the bot itself writes over it after
        "Not me"."""
        asked, self._asked = self._asked, {}
        for owner, box in asked.items():
            box["over"] = True
            if delete:
                self._put("deleteMessage", {"chat_id": owner}, box)

    def asked(self, question: dict) -> dict:
        """question: {req, browser, origin, same, others}; same: None when nobody knows, and then nothing says so."""
        pc, mark, others = self.config.pc, tag(self.config.pc), question["others"]
        more = f" {others} more {'is' if others == 1 else 'are'} waiting." if others else ""
        where = {True: "same network as your phone, ", False: "not the same network as your phone, "}
        text = (f"A browser wants to control {pc}: {question['browser']}, {where.get(question['same'], '')}"
                f"{time.strftime('%H:%M', time.localtime(self.clock.wall()))}.{more}")
        check = {"text": "Check", "web_app": {"url": f"{question['origin']}/tg/?pc={quote(pc)}&view=approve"}}
        keys = {"inline_keyboard": [[check, _button("Not me", f"vpc:deny:{mark}:{question['req']}")]]}
        new = not self._asked
        silent = not new or not self._with_sound()
        told = self._push(text, silent, "access", "approve", "ask") if new else {}
        for owner in self.config.owner_ids:
            box = self._asked.setdefault(owner, {"id": 0, "over": False})
            self._put("sendMessage", {
                "chat_id": owner, "text": self._text(text), "parse_mode": "HTML", "protect_content": True,
                "disable_notification": silent, "reply_markup": keys}, box, told)
        return self._asked                  # its chat messages; each has an `id` once Telegram has taken it

    def _with_sound(self) -> bool:
        now = self.clock.now()
        sounds = [t for t in self.core.store.state["web"]["sounds"] if now - t < 86400]
        if len(sounds) >= SOUNDS_A_DAY:
            return False
        self.core.store.edit_quietly("state", lambda new: new["web"].update(sounds=[*sounds, now]))
        return True

    # how it is sent

    def _push(self, text: str, silent: bool, kind: str, view: str, mark: str) -> dict:
        """Hands it to the area `push`, when there is one. `took` of what this returns says whether a phone has it."""
        told = {"kind": kind}
        if self.core.push:
            took = asyncio.get_running_loop().create_future()
            given = {"kind": kind, "text": text, "view": view, "tag": mark, "silent": silent}
            try:
                self._phones.put_nowait((given, took))
                told["took"] = took
            except asyncio.QueueFull:
                journal("a notification was left out: too many are waiting")
        return told

    def _put(self, method: str, payload: dict, box: dict | None = None, told: dict | None = None) -> None:
        """box: {id, over} of the question that this belongs to; its id is known once it was sent. A message without
        one is kept until Telegram has it."""
        if not self.api.on:
            return
        if box is None and method == "sendMessage":
            self.kept.add(payload, told or {})
            return
        try:
            self._queue.put_nowait((self.kept.last, method, payload, box, told or {}))
        except asyncio.QueueFull:
            journal("a message was left out: too many are waiting")

    def leaving(self, payload: dict) -> dict:
        """The message as it goes out now: one that waited may leave when another bot reads the chat."""
        if not (self.config.old_bot_answers() or self._unit_of_before()):
            return dict(payload)
        return at_the_pc(payload, bool(self.core.login.data.get("trusts")))

    def _unit_of_before(self) -> bool:
        """A switch that was cut or went back, and the commands by hand, set neither flag of setup.json. A unit that
        is missing or does not run /opt/vpc says it all the same (contracts 28.6)."""
        if not self.bot_unit:
            return False
        try:
            return "/opt/vpc" not in self.bot_unit.read_text("utf-8", "replace")
        except OSError:
            return True

    async def work(self) -> None:
        await asyncio.gather(self._to_phones(), self._to_chat(), self.kept.work())

    async def _to_phones(self) -> None:
        while True:
            given, took = await self._phones.get()
            took.set_result(await self._tell(given))

    async def _to_chat(self) -> None:
        while True:
            try:
                before, *message = await self._queue.get()
                await self.kept.reached(before)
                await self._send(*message)
            except Exception as error:          # one message that breaks must not end all that follow
                self.core.broke(error)

    async def _send(self, method: str, payload: dict, box: dict | None, told: dict) -> None:
        payload = self.leaving(payload)
        if box and box["id"]:
            method = "editMessageText" if method == "sendMessage" else method
            payload["message_id"] = box["id"]
        elif method == "deleteMessage":
            return                              # it was never sent
        if "took" in told and await told["took"]:
            payload["disable_notification"] = True          # nothing rings twice
        def over() -> bool:
            return bool(box) and box["over"]
        answer = await self.api.deliver(method, payload, over)
        if method == "editMessageText" and answer is None and not over():       # he has deleted the message
            del payload["message_id"]
            method, answer = "sendMessage", await self.api.deliver("sendMessage", payload, over)
        if box and method == "sendMessage":
            box["id"] = answer or 0

    async def _tell(self, given: dict) -> bool:
        """Whether a phone has it. The area answers within 5 s; when it is slow, breaks or says anything but True, the
        chat rings as if there were no notifications. Not wait_for: that waits for a task that will not end."""
        try:
            task = self.core.spawn(self.core.push.tell(**given))
            done, _ = await asyncio.wait({task}, timeout=PUSH_MAX)
            if not done:
                task.cancel()
                journal("the notification took too long; the chat rings instead")
            return bool(done) and not task.cancelled() and not task.exception() and task.result() is True
        except Exception as error:              # it is no coroutine, or the area is only half there
            self.core.broke(error)
            return False
