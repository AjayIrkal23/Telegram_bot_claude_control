"""The app's own terminals of the user. They live on a tmux server of their own that reads only the app's config. The server
and every terminal have a systemd scope of their own, so the agent may end and start again without ending them, and what
runs out of memory in one does not take the others along. What is there is always read from tmux, never remembered."""
import asyncio
import base64
import json
import os
import re
import secrets
import time
from pathlib import Path

import sessions  # the bot's own module, which lies beside the package vpc

from ... import common
from ...common.files.paths import shown
from ...common.protocol import VpcError
from ..env import in_thread, run
from .tmux import Tmux, state, surroundings

CONF = Path(common.__file__).with_name("term.tmux.conf")
MOST = 8
STOP = 10                               # seconds that a program gets to end when its terminal is closed with everything
GLANCE = 0.9                            # so old may be what somebody sees who only watches
FROM_THE_DESKTOP = ("DISPLAY", "XAUTHORITY", "SSH_AUTH_SOCK")
_ID = re.compile(r"t[0-9a-f]{8}")


def unit(term: str) -> str:
    return f"vpcterm-{term}.scope"


def scope(name: str, version: int, *more: str) -> list[str]:
    """OOMPolicy: when the kernel ends one program of it, the others go on; scopes know that since systemd 253."""
    policy = ["-p", "OOMPolicy=continue"] if version >= 253 else []
    return ["/usr/bin/systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={name}", *more, *policy, "--"]


def where(folder: str) -> str:
    """For tmux -c, which reads #(…) as a command and a `;` at the end as the end of its own command."""
    return folder.replace("#", "##").rstrip("/") + "/"


def title_of(text: str) -> str:
    if not text.strip() or not text.isprintable():
        raise VpcError("bad_args", "A name is one line without control characters.")
    return text.strip()


class Terminals:
    def __init__(self, state_dir: str):
        """In a state folder of a test the socket lies there and nothing gets a scope: the real server is never met."""
        real = state_dir == os.path.expanduser("~/.local/state/vpc")
        self.tmux = Tmux(*(["-L", "vpc-term"] if real else ["-S", f"{state_dir}/term.sock"]), "-f", str(CONF))
        self.scoped, self.server = real, "vpc-term-server"
        self._making = asyncio.Lock()
        self._look: asyncio.Future | None = None
        self._seen: tuple[float, list[dict]] = (-1e9, [])

    # what is there

    async def rows(self) -> list[dict]:
        """Every terminal of the user, the oldest first."""
        found = [row for pane in await self.tmux.panes() if (row := self._row(pane))]
        found.sort(key=lambda row: (row["created"], row["id"]))
        self._seen = time.monotonic(), found
        return found

    @staticmethod
    def _row(pane: dict) -> dict | None:
        try:
            meta = json.loads(base64.b64decode(pane["@meta"], validate=True))
            if not _ID.fullmatch(pane["session_name"]):
                return None
            now = state(pane)                   # of a pane that has ended tmux does not know the folder
            return {"id": pane["session_name"], "title": str(meta["title"]), "root": False,
                    "created": int(pane["session_created"]), "viewers": int(pane["session_attached"]),
                    "pid": int(pane["pane_pid"]), "meta": meta, **now,
                    "folder": now["folder"] or shown(str(meta["folder"])),
                    "moved": max(int(pane["session_activity"]), int(pane["window_activity"] or 0))}
        except (ValueError, KeyError, TypeError):
            return None                         # not one of ours

    async def glance(self) -> list[dict]:
        """The same for those who only watch: several of them share one look at tmux."""
        if time.monotonic() - self._seen[0] < GLANCE:
            return self._seen[1]
        if self._look is None or self._look.done():
            self._look = asyncio.ensure_future(self.rows())
        return await asyncio.shield(self._look)

    async def find(self, term: str) -> dict:
        for row in await self.rows():
            if row["id"] == term:
                return row
        raise VpcError("not_found", "That terminal has been closed.")

    # what is done with them

    async def new(self, folder: str, title: str | None, cols: int, rows: int, desktop: dict) -> str:
        if not await asyncio.to_thread(lambda: os.path.isdir(folder) and os.access(folder, os.X_OK)):
            raise VpcError("not_found", "That folder is not there, or it is closed to you.")    # tmux would say nothing
        title = title_of(title) if title else shown(os.path.basename(folder.rstrip("/")) or "/")[:60]
        login = await in_thread(sessions.login_env)
        for name in FROM_THE_DESKTOP:           # on X11 the login itself does not know the display
            if desktop.get(name):
                login.setdefault(name, desktop[name])
        login["CLAUDE_CODE_TMUX_TRUECOLOR"] = "1"
        async with self._making:
            if len(await self.rows()) >= MOST:
                raise VpcError("busy", f"There are {MOST} terminals already. Close one first.")
            await self._serve()
            term = f"t{secrets.token_hex(4)}"
            own = scope(unit(term), await self._version(), "-p", f"TimeoutStopSec={STOP}") if self.scoped else []
            # several words after the options are run as they are, without a shell
            await self.tmux("new-session", "-d", "-s", term, "-x", str(cols), "-y", str(rows), "-c", where(folder),
                            "/usr/bin/env", "-i", *(f"{key}={value}" for key, value in login.items()), *own,
                            login["SHELL"], "-l", ";", "set-option", "-t", f"={term}:", "remain-on-exit", "on",
                            ";", "set-option", "-t", f"={term}:", "@meta", self._meta(title, folder, time.time()))
        return term

    async def _serve(self) -> None:
        if await self.tmux.runs():
            return
        # the second name is for a scope of the first that something still holds although its server is gone
        for name in (self.server, f"{self.server}-{secrets.token_hex(3)}") if self.scoped else ("",):
            front = scope(name, await self._version()) if name else []
            _, _, err = await run([*front, *self.tmux.argv, "start-server"], env=surroundings())
            if await self.tmux.runs():
                return
        raise VpcError("failed", (err.strip().splitlines() or ["The terminals do not start."])[-1][:200])

    @staticmethod
    async def _version() -> int:
        found = re.match(r"systemd (\d+)", (await run(["systemctl", "--version"]))[1])
        return int(found[1]) if found else 0

    @staticmethod
    def _meta(title: str, folder: str, created: float) -> str:
        data = {"title": title, "folder": folder, "root": False, "created": int(created)}
        return base64.b64encode(json.dumps(data).encode()).decode()

    async def rename(self, term: str, title: str) -> None:
        meta = (await self.find(term))["meta"]
        await self.tmux("set-option", "-t", f"={term}:", "@meta",
                        self._meta(title_of(title), str(meta.get("folder")), meta.get("created") or 0))

    async def end(self, term: str, everything: bool = False) -> None:
        """Closes it: its shell and the jobs of the shell get a hang-up. everything: also what has left the shell."""
        await self.tmux("kill-session", "-t", f"={term}")
        if everything and self.scoped:
            rc, _, err = await run(["systemctl", "--user", "stop", unit(term)], timeout=STOP + 20, env=surroundings())
            if rc not in (0, 5):                # 5: not loaded, there was nothing left in it
                raise VpcError("failed", (err.strip().splitlines() or ["Something of it still runs."])[-1][:200])

    async def alone(self, row: dict) -> bool:
        """Whether nothing but its shell is left in it."""
        if self.scoped:
            _, out, _ = await run(["systemctl", "--user", "show", unit(row["id"]), "-p", "TasksCurrent", "--value"],
                                  env=surroundings())
            return out.strip() == "1"
        children = Path(f"/proc/{row['pid']}/task/{row['pid']}/children")
        return not (await asyncio.to_thread(children.read_text)).split()
