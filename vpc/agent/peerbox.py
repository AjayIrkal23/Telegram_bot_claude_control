"""What the other PCs want of the bot of this one (contracts 26.5, 26.7), until the bot takes it with ctl
`peer_wait`: `yours` and `bye` wait a moment, a question for a day, and `forget` of this PC stays on the disk until
the list of the bot shows that it is done. The same file holds the ids of the questions of the last day."""
import asyncio
from collections import deque

from ..common.protocol import VpcError
from .config import Saved

DAY, AGAIN, QUESTIONS, REPEATS, TAKEN_WITHIN = 86400, 60, 20, 200, 4
ASKED = ":asked"        # beside the names, none of which has a colon: host -> [when, id] of a new question, [when] of one more


class Box:
    def __init__(self, app, path: str):
        self.app = app
        self.items: deque = deque()             # (item, future the sender waits on or None, when it came)
        self.forgotten = Saved(path)            # name -> [when it was asked, when it was last handed out or 0]; and ASKED
        self.seen: deque = deque(maxlen=200)    # (host, update) of `yours`: a second one is not said twice
        self.came = asyncio.Event()
        self.turn = 0                           # only the newest wait gets anything

    async def ask_bot(self, item: dict) -> bool:
        """For `yours` and `bye`: True when the bot has taken it."""
        taken = asyncio.get_running_loop().create_future()
        entry = (item, taken, self.app.clock.mono())
        self.items.append(entry)
        self.came.set()
        try:
            return await asyncio.wait_for(taken, TAKEN_WITHIN)
        except asyncio.TimeoutError:
            if entry in self.items:
                self.items.remove(entry)
            raise VpcError("busy", "The bot does not listen here.") from None

    def question(self, host: str, item: dict) -> None:
        """Twenty new questions from each PC in 24 hours, told by their id, and apart from those REPEATS messages more
        about them: one question is several (its copy, "busy", "done"). Counted when they come, because the bot takes
        each at once, and written down before it waits, so that a restart of the agent gives no twenty more."""
        ident = item["args"].get("question", {}).get("id")      # the caller has checked its form
        now = self.app.clock.now()          # abs: one that was counted by a clock far ahead falls out as well
        asked = {of: kept for of, came in self.forgotten.get(ASKED, {}).items()
                 if (kept := [one for one in came if abs(now - one[0]) < DAY])}
        mine = asked.get(host, [])
        known = {one[1] for one in mine if len(one) > 1}
        again = ident in known
        if len(mine) - len(known) >= REPEATS if again else len(known) >= QUESTIONS:
            raise VpcError("busy", "Too many questions came here today.")
        self.forgotten[ASKED] = asked | {host: [*mine, [now] if again else [now, ident]]}
        self.items.append((item, None, self.app.clock.mono()))
        self.came.set()

    def forgot(self, name: str) -> None:
        """Each ask is one of its own, told by `at`: the bot carries it out once, however often it is handed out."""
        self.forgotten[name] = [self.app.clock.now(), 0]
        self.came.set()

    def _forgets(self) -> list:
        return [(name, kept) for name, kept in self.forgotten.items() if name != ASKED]

    def done(self, listed: list, peers: set) -> None:
        """The bot has said which PCs stand on its list: what it was handed and is no longer there is done."""
        for name, (_, handed) in self._forgets():
            if name in peers or (handed and name not in listed):
                del self.forgotten[name]

    def _next(self) -> dict | None:
        now = self.app.clock.now()
        for name, (asked, handed) in self._forgets():
            if not handed or now - handed >= AGAIN:
                self.forgotten[name] = [asked, now]
                return {"from": self.app.pc, "op": "forget", "args": {"name": name, "at": asked}}
        while self.items:
            item, taken, when = self.items.popleft()
            if taken is None:
                if self.app.clock.mono() - when < DAY:
                    return item
            elif not taken.done():
                taken.set_result(True)
                return item
        return None

    async def wait(self, seconds: float) -> dict | None:
        self.turn += 1
        mine, end = self.turn, self.app.clock.mono() + seconds
        self.came.set()                         # an older wait ends: its asker is taken to be gone
        await asyncio.sleep(0)
        while mine == self.turn:
            if found := self._next():
                return found
            if (left := end - self.app.clock.mono()) <= 0:
                break
            self.came.clear()
            await self.app.clock.wait(self.came, min(left, AGAIN))
        return None
