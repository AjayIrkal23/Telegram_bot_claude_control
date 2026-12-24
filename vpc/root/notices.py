"""Messages in his chat (contracts 16): only what he has to know or answer. One worker sends them one after the
other; a PC without a network keeps them and tries again (botapi.py). A phone that takes notifications hears of it
first, and the chat then makes no sound (contracts 19)."""
import asyncio
import hashlib
import html
import time
from urllib.parse import quote

from vpc.common.protocol import VpcError

from .audit import journal
from .botapi import BotApi
from .config import APP

WAITING_MAX, AN_HOUR, SOUNDS_A_DAY, PUSH_MAX = 50, 20, 3, 5


def tag(pc: str) -> str:
    """The PC in the data of a button, exactly as the bot's views.tag makes it."""
    return pc if len(pc.encode()) <= 12 and ":" not in pc else hashlib.sha1(pc.encode()).hexdigest()[:10]


def _button(text: str, data: str) -> dict:
    return {"text": text, "callback_data": data}


class Notices:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.api = BotApi(core.config)
        self._queue: asyncio.Queue = asyncio.Queue(WAITING_MAX)
        self._asked: dict[int, dict] = {}       # owner -> the box of the question that is open
        self._times: dict[str, list[float]] = {}

    # what is said

    def _keys(self, *first: dict) -> dict:
        mark = tag(self.config.pc)
        rows = [list(first)] if first else []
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

    def paired(self, label: str, platform: str) -> None:
        self.say(f"New device: {label} ({platform}) can now control {self.config.pc}.",
                 push=("access", "paired", "paired"))

    def web_added(self, label: str, device: str) -> None:
        self.say(f"{label} is connected.", False, _button("Remove", f"vpc:remove:{tag(self.config.pc)}:{device}"),
                 push=("access", "paired", "paired"))

    def lockout(self, text: str) -> None:
        self.say(text, push=("access", "paired", "lockout"))

    def reverted(self, what: str, stuck: bool = False) -> None:
        """A change of vpc-root or of the agent went back by itself, or (stuck) could not be put back."""
        end = "could not be put back. Look at it." if stuck else "went back after 60 s."
        self.say(f"{what[:200]} on {self.config.pc} {end}", silent=True, push=("change", "activity", "change"))

    def code_changed(self) -> None:
        self.say(f"The code of {APP} on {self.config.pc} changed.", push=("access", "activity", "code"))

    def damaged(self, names: list[str]) -> None:
        """Notes of ours that could not be read; what they held is closed (store.py)."""
        self.say(f"Notes of {APP} on {self.config.pc} were damaged ({', '.join(names)}). What they held is "
                 "closed. At the PC: sudo vpc status, then sudo vpc on, pin or pair.",
                 push=("access", "activity", "code"))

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

    def watched(self, kind: str, text: str, view: str, mark: str, silent: bool) -> None:
        """What the agent has seen (a job, a disk, another PC): for the phones only."""
        self._enough("notice")
        self._push(text, silent, kind, view, mark)

    # the question about a browser: one message that changes in place

    def over(self, delete: bool = True) -> None:
        """The question has its answer or its end. delete: its message goes; the bot itself writes over it after
        "Not me"."""
        asked, self._asked = self._asked, {}
        for owner, box in asked.items():
            box["over"] = True
            if delete:
                self._put("deleteMessage", {"chat_id": owner}, box)

    def asked(self, question: dict) -> None:
        """question: {req, browser, origin, same, others}; same: None when nobody knows, and then nothing says so."""
        pc, mark = self.config.pc, tag(self.config.pc)
        more = f" {question['others']} more are waiting." if question["others"] else ""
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

    def _with_sound(self) -> bool:
        now = self.clock.now()
        sounds = [t for t in self.core.store.state["web"]["sounds"] if now - t < 86400]
        if len(sounds) >= SOUNDS_A_DAY:
            return False
        self.core.store.edit_quietly("state", lambda new: new["web"].update(sounds=[*sounds, now]))
        return True

    # how it is sent

    def _push(self, text: str, silent: bool, kind: str, view: str, mark: str) -> dict:
        """Hands it to the area `push`, when there is one. What this returns holds `took` once a phone has it."""
        told = {"kind": kind}
        if self.core.push:
            self._put("push", {"kind": kind, "text": text, "view": view, "tag": mark, "silent": silent}, told=told)
        return told

    def _put(self, method: str, payload: dict, box: dict | None = None, told: dict | None = None) -> None:
        """box: {id, over} of the question that this belongs to; its id is known once it was sent."""
        if method != "push" and not self.api.on:
            return
        try:
            self._queue.put_nowait((method, payload, box, told or {}))
        except asyncio.QueueFull:
            journal("a message was left out: too many are waiting")

    async def work(self) -> None:
        while True:
            method, payload, box, told = await self._queue.get()
            if method == "push":
                told["took"] = await self._tell(payload)
                continue
            if box and box["id"]:
                method = "editMessageText" if method == "sendMessage" else method
                payload["message_id"] = box["id"]
            elif method == "deleteMessage":
                continue                        # it was never sent
            if told.get("took"):
                if told["kind"] == "forward":
                    continue
                payload["disable_notification"] = True      # nothing rings twice
            answer = await self.api.deliver(method, payload, lambda box=box: bool(box) and box["over"])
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
