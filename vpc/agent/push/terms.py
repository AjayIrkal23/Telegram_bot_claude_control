"""A command in a terminal of the app that ran for a minute or longer has ended, and nobody was looking at it."""
import os

from ...common import mask

EVERY, LONG = 10, 60
SHELLS = {"bash", "zsh", "sh", "fish", "dash"}


class Terms:
    kind = "job"                        # the same switch: "A long job or command has ended"

    def __init__(self, watch):
        self.watch, self.app = watch, watch.app
        self._busy: dict[str, tuple[float, str]] = {}           # terminal -> (since when, the program in front)

    async def wait(self) -> None:
        await self.app.clock.sleep(EVERY)

    def forget(self) -> None:
        self._busy = {}

    async def look(self) -> None:
        rows = (await self.app.topics.read_once("terms"))["rows"]
        before, self._busy = self._busy, {}
        for row in rows:
            command = os.path.basename(str(row.get("command") or "")).lstrip("-")
            since, name = before.get(row["id"], (self.app.clock.now(), command))
            if command and command not in SHELLS and not row.get("dead"):
                self._busy[row["id"]] = since, command
            elif row["id"] in before and self.app.clock.now() - since >= LONG and row["id"] not in self.app.sockets.seen():
                # Only the program's name: its arguments may hold anything.
                title = mask.command(str(row.get("title") or "a terminal"))[:120]
                await self.watch.tell("job", f"{name[:40]} in {title} has ended.", "terminal", f"term:{row['id']}")
