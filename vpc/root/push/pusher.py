"""core.push (contracts 19.5): tells the devices that want to hear of it, and says whether a phone has taken it. Then
the message in the chat makes no sound; whatever is doubtful counts as no, and the chat rings."""
import asyncio
import dataclasses
import secrets

from vpc.common.protocol import VpcError

from ..audit import journal
from . import message
from .message import Note
from .sender import GONE, TOOK, Answer, Sender
from .subs import Subs

FIRST, TEST = 4.5, 10                   # seconds; notices.py gives up after 5
SLOW = 20                               # for what no chat waits for: a try that is given up too early comes twice
ONCE = ("access", "change", "forward")  # the chat has them too: one try
KEPT = ("disk",)                        # stays true and is seen once: it waits for somebody who takes it
WAITS = (15, 60, 300)                   # after these seconds the others are tried again
KEPT_WAITS = (*WAITS, *[3600] * 24)     # and what is kept then every hour, for a day
WAITING_MAX, AN_HOUR = 50, 30
FRESH = 14 * 86400                      # a phone that lay in a drawer for longer does not silence the chat
POLL = 1.0


class Push:
    def __init__(self, core):
        self.core, self.config, self.clock = core, core.config, core.clock
        self.subs, self.sender = Subs(core), Sender(core)
        self._waiting: dict[tuple[str, str], Note] = {}         # (device, tag) -> what is tried again later
        self._times: dict[str, list[float]] = {}                # device -> its messages of the last hour
        self._locks = 0                                         # how often everything was locked

    async def tell(self, kind: str, text: str, view: str = "", tag: str = "", silent: bool = False) -> bool:
        note = Note(kind, text, view, tag or f"once-{secrets.token_hex(6)}", silent, self.clock.wall())
        devices = [device for device in self.subs.who(kind, lost=kind in KEPT) if self._enough(device, kind)]
        sends = [self.core.spawn(self._first(device, note)) for device in devices]
        if sends:               # the answer is due within 5 s; a try that no chat waits for goes on behind it
            await asyncio.wait(sends, timeout=None if kind in ONCE else FIRST)
        return any(send.done() and send.result() for send in sends)

    def renewed(self, device: str) -> None:
        """This browser has brought a subscription: what waits for one goes out now."""
        kinds = (self.subs.of(device) or {}).get("kinds", [])
        for (owner, _), note in list(self._waiting.items()):
            if owner == device and note.kind in KEPT and note.kind in kinds:
                self.core.spawn(self._first(device, dataclasses.replace(note)))     # a new one ends the old wait

    async def test(self, device: str) -> None:
        """At once, also in quiet hours, to the device that asks."""
        if not (self.subs.of(device) or {}).get("sub"):
            raise VpcError("not_found", "Notifications are not switched on here.")
        note = Note("test", f"This is a test from {self.config.pc}.", "app", "test", False, self.clock.wall())
        answer = await self._try(device, note, TEST)
        if answer.status not in TOOK:
            raise VpcError("failed", f"The push service said {answer.status}." if answer.status
                           else "The push service did not answer.")

    def lapse(self) -> None:
        self._locks += 1
        self._waiting.clear()
        self.subs.lapse()

    def _enough(self, device: str, kind: str) -> bool:
        """At most thirty an hour for one device; who gets in or tries to is never left out."""
        if kind == "access":
            return True
        now = self.clock.now()
        times = [t for t in self._times.get(device, []) if now - t < 3600]
        if len(times) >= AN_HOUR:
            journal("a notification was left out: thirty an hour are enough for one device")
            return False
        self._times[device] = [*times, now]
        return True

    async def _first(self, device: str, note: Note) -> bool:
        self._waiting.pop((device, note.tag), None)             # this one is newer
        locks = self._locks
        answer = await self._try(device, note, FIRST if note.kind in ONCE else SLOW)
        if note.kind not in ONCE and locks == self._locks and self._owed(note, answer):     # not past a lock
            self._keep(device, note, answer)
        entry = self.core.devices.all.get(device)
        return bool(answer.status in TOOK and entry and entry["phone"]
                    and self.clock.now() - entry["last_used"] < FRESH)

    async def _try(self, device: str, note: Note, seconds: float) -> Answer:
        mine, entry = self.subs.of(device), self.core.devices.all.get(device)
        if not mine or not mine["sub"]:
            return Answer(GONE[0])
        sub, origin = mine["sub"], entry["origin"]
        quiet = note.kind not in ("access", "test") and message.in_quiet_hours(mine["quiet"], self.clock.wall())
        silent = note.silent or quiet
        text = message.build(self.config.pc, origin, note, silent)
        answer = await self.sender.send(sub, text, note, silent, seconds, lambda: self.subs.holds(device, sub))
        if answer.status in GONE:
            if self.subs.holds(device, sub):    # else it was locked, or the browser has handed it in anew meanwhile
                self.subs.drop(sub["endpoint"])
        elif answer.status not in TOOK:
            journal(f"a notification was not taken: status {answer.status} {answer.reason}".rstrip())
        return answer

    # again, for what stands in no chat; a restart of vpc-root forgets it

    @staticmethod
    def _owed(note: Note, answer: Answer) -> bool:
        """Whether it is to be tried again. What is kept also waits when the subscription is dead."""
        return answer.again or (note.kind in KEPT and answer.status in GONE)

    def _keep(self, device: str, note: Note, answer: Answer) -> None:
        if len(self._waiting) >= WAITING_MAX:
            del self._waiting[next(iter(self._waiting))]
            journal("a notification was left out: too many are waiting")
        self._waiting[device, note.tag] = note
        self.core.spawn(self._again(device, note, answer))

    async def _again(self, device: str, note: Note, answer: Answer) -> None:
        mine = (device, note.tag)
        for wait in KEPT_WAITS if note.kind in KEPT else WAITS:
            until = self.clock.now() + (answer.after or wait)
            while (left := until - self.clock.now()) > 0:
                await asyncio.sleep(min(POLL, left))
            if self._waiting.get(mine) is not note:             # a newer one took its place, or everything was locked
                return
            if note.kind not in (self.subs.of(device) or {}).get("kinds", []):      # he does not want it any more
                break
            answer = await self._try(device, note, SLOW)        # without a subscription nothing is sent
            if not self._owed(note, answer):
                break
        else:
            journal("a notification was given up: the push service did not take it")
        if self._waiting.get(mine) is note:
            del self._waiting[mine]
