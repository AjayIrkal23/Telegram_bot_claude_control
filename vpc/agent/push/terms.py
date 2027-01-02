"""A command in a terminal of the app that ran for a minute or longer has ended, and nobody was looking at it."""
import os

from ...common import mask
from ..env import in_thread
from . import front

EVERY, LONG = 10, 60


class Terms:
    kind = "job"                        # the same switch: "A long job or command has ended"

    def __init__(self, watch):
        self.watch, self.app = watch, watch.app
        self._busy: dict[str, tuple[float, str]] = {}           # terminal -> (since when, the program in front)
        self._roots: set[str] = set()                           # those of root when vpc-root last listed any
        self._untold: list[tuple[str, str]] = []                # (words, tag) that vpc-root has not taken yet

    async def wait(self) -> None:
        await self.app.clock.sleep(EVERY)

    def forget(self) -> None:
        self._busy, self._untold = {}, []

    async def look(self) -> None:
        rows = (await self.app.topics.read_once("terms"))["rows"]
        before, self._busy = self._busy, {}
        if roots := {row["id"] for row in rows if row.get("root")}:
            self._roots = roots
        else:                           # vpc-root may just not have answered: what runs in its terminals goes on
            self._busy = {term: held for term, held in before.items() if term in self._roots}
        named = {row["id"]: os.path.basename(str(row.get("command") or "")).lstrip("-") for row in rows}
        # what the system sees in front of the shell counts first: a script keeps its name while it runs other programs
        held = await in_thread(front.holders, named) if named else {}
        for row in rows:
            command = held.get(row["id"]) or ("" if named[row["id"]] in front.SHELLS else named[row["id"]])
            since, name = before.get(row["id"], (self.app.clock.mono(), command))       # a clock that is set does not count
            if command and not row.get("dead"):
                self._busy[row["id"]] = since, command
            elif row["id"] in before and self.app.clock.mono() - since >= LONG and row["id"] not in self.app.sockets.seen():
                # Only the program's name: its arguments may hold anything.
                title = mask.command(str(row.get("title") or "a terminal"))[:120]
                self._untold.append((f"{name[:40]} in {title} has ended.", f"term:{row['id']}"))
        while self._untold:
            words, tag = self._untold[0]
            if not await self.watch.tell("job", words, "terminal", tag):
                break                                           # at the next look
            del self._untold[0]
