"""The messages of the chat until Telegram has them (contracts 16): each one is in state.json before its first try and
leaves it when Telegram has taken it, or has refused it for good. One that waits for the network holds up no other."""
import asyncio
import time

from .audit import journal

KEPT = 50
LATE = 600          # seconds; what comes later than this says when it happened


class Kept:
    def __init__(self, notices):
        self.notices = notices
        self.notes: dict[int, dict] = {note["n"]: note for note in notices.core.store.state["chat"]}
        self.last = max(self.notes, default=0)          # never given twice: a timer of a dropped one finds nothing
        self.told: dict[int, dict] = {}                 # number -> what says whether a phone has it
        self.pause: dict[int, float] = {}
        self.due: asyncio.Queue = asyncio.Queue()
        self.untried, self.moved = set(self.notes), asyncio.Event()     # for what has to come after them
        for number in self.notes:
            self.due.put_nowait(number)

    def add(self, payload: dict, told: dict) -> None:
        self.last += 1
        self.notes[self.last] = {"n": self.last, "at": int(self.notices.clock.wall()), "payload": payload}
        if "took" in told:
            self.told[self.last] = told
        self.untried.add(self.last)
        self.due.put_nowait(self.last)
        while len(self.notes) > KEPT:                   # the oldest silent ones go first
            silent = (n for n, note in self.notes.items() if note["payload"]["disable_notification"])
            self._drop(next(silent, next(iter(self.notes))))
        self._write()

    def _write(self) -> None:
        self.notices.core.store.edit_quietly("state", lambda new: new.update(chat=list(self.notes.values())))

    def _drop(self, number: int) -> None:
        for held in (self.notes, self.told, self.pause):
            held.pop(number, None)
        self._tried(number)

    def _tried(self, number: int) -> None:
        self.untried.discard(number)
        self.moved.set()

    async def reached(self, last: int) -> None:
        """Until each message up to `last` has had its first try: the question about a browser comes after what was
        said before it. It does not wait for what waits for the network."""
        while any(number <= last for number in self.untried):
            self.moved.clear()
            await self.moved.wait()

    def _strike(self, number: int) -> None:
        self._drop(number)
        self._write()

    async def work(self) -> None:
        while True:
            number = await self.due.get()
            try:
                await self._try(number)
            except Exception as error:      # one message that breaks must not end all that follow
                self.notices.core.broke(error)
            self._tried(number)

    async def _try(self, number: int) -> None:
        told = self.told.pop(number, None)
        took = bool(told) and await asyncio.shield(told["took"])
        note = self.notes.get(number)
        if note is None:                    # more than fifty waited
            return
        if took and told["kind"] == "forward":
            return self._strike(number)
        if took:
            note["payload"]["disable_notification"] = True          # nothing rings twice
            self._write()
        api, payload = self.notices.api, self.notices.leaving(note["payload"])
        if not api.on or payload["chat_id"] not in self.notices.config.owner_ids:
            return self._strike(number)
        if self.notices.clock.wall() - note["at"] > LATE:
            head, _, rest = payload["text"].partition("\n")
            payload["text"] = f"{head}\nAt {time.strftime('%H:%M', time.localtime(note['at']))}: {rest}"
        status, answer = await api.post("sendMessage", payload)
        if status == 200 or 400 <= status < 500 and status != 429:
            if status != 200:
                journal(f"a message for the chat could not be sent: sendMessage, status {status}")
            return self._strike(number)
        after = answer.get("parameters", {}).get("retry_after") if status == 429 else None
        if number not in self.pause:
            journal(f"a message for the chat waits for Telegram: status {status}")
        pause = min(after, api.waits[-1]) if type(after) is int else self.pause.get(number, api.waits[0])
        self.pause[number] = min(pause * 2, api.waits[-1])
        asyncio.get_running_loop().call_later(pause, self.due.put_nowait, number)
