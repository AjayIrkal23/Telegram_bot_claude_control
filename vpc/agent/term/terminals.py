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
CGROUPS = "/sys/fs/cgroup"
GLANCE = 0.9                           # so old may be what somebody sees who only watches
FROM_THE_DESKTOP = ("DISPLAY", "XAUTHORITY", "SSH_AUTH_SOCK")
JOINERS = "\u200c\u200d"                # inside words of Hindi and Kannada and inside an emoji; to Python not printable
_ID = re.compile(r"t[0-9a-f]{8}")


def unit(term: str) -> str:
    return f"vpcterm-{term}.scope"


def scope(name: str, version: int, *more: str) -> list[str]:
    """OOMPolicy: when the kernel ends one program of it, the others go on; scopes know that since systemd 253."""
    policy = ["-p", "OOMPolicy=continue"] if version >= 253 else []
    return ["/usr/bin/systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={name}", *more, *policy, "--"]


def where(folder: str) -> str:
    """As an argument of tmux, which reads a `;` at the end as the end of its own command."""
    return folder.rstrip("/") + "/"


def title_of(text: str) -> str:
    seen = "".join(c for c in text if c not in JOINERS)
    if not seen.strip() or not seen.isprintable():
        raise VpcError("bad_args", "A name is one line without control characters.")
    return text.strip()


def title_from(folder: str) -> str:
    """The folder's own name as one line that can be seen: a folder may be called anything."""
    name = shown(os.path.basename(folder.rstrip("/")))
    return "".join(c if c.isprintable() or c in JOINERS else " " for c in name).strip()[:60] or "/"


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
        began = time.monotonic()
        found = [row for pane in await self.tmux.panes() if (row := self._row(pane))]
        found.sort(key=lambda row: (row["created"], row["id"]))
        if began >= self._seen[0]:              # a look that began earlier must not hide what a later one has seen
            self._seen = began, found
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
        title = title_of(title) if title else title_from(folder)
        login = await in_thread(sessions.login_env)
        for name in FROM_THE_DESKTOP:           # the desktop knows its own; the login only guesses the display
            if desktop.get(name):
                login[name] = desktop[name]
        login["CLAUDE_CODE_TMUX_TRUECOLOR"] = "1"
        async with self._making:
            if len(await self.rows()) >= MOST:
                raise VpcError("busy", f"There are {MOST} terminals already. Close one first.")
            term = f"t{secrets.token_hex(4)}"
            own = scope(unit(term), await self._version(), "-p", f"TimeoutStopSec={STOP}") if self.scoped else []
            for left in (2, 1, 0):
                await self._serve()
                # Several words after the options are run as they are, without a shell. `env` goes to the folder: the -c of
                # tmux reads #(…) as a command and #[…] as a style, each version in its own way, and where it cannot go it
                # says nothing and takes the home folder.
                try:
                    await self.tmux("new-session", "-d", "-s", term, "-x", str(cols), "-y", str(rows), "-c", "/",
                                    "/usr/bin/env", "-i", "-C", where(folder),
                                    *(f"{key}={value}" for key, value in login.items()), *own,
                                    login["SHELL"], "-l", ";", "set-option", "-t", f"={term}:", "remain-on-exit", "on",
                                    ";", "set-option", "-t", f"={term}:", "@meta", self._meta(title, folder, time.time()))
                    break
                except VpcError as error:       # the server ends with its last session: one that is on its way out takes nothing
                    if not left or not any(said in error.msg for said in sessions.GOING):
                        raise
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
        """Closes it: its shell and the jobs of the shell get a hang-up. everything: also what has left the shell.
        What another device or the sweep has closed a moment before is closed."""
        rc, _, err = await self.tmux.run("kill-session", "-t", f"={term}")
        if rc and any(row["id"] == term for row in await self.rows()):
            raise VpcError("failed", (err.strip().splitlines() or ["It does not close."])[-1][:200])
        if everything and self.scoped:
            await self._empty(unit(term))
            rc, _, err = await run(["systemctl", "--user", "stop", unit(term)], timeout=STOP + 20, env=surroundings())
            if rc not in (0, 5):                # 5: not loaded, there was nothing left in it
                raise VpcError("failed", (err.strip().splitlines() or ["Something of it still runs."])[-1][:200])

    async def _empty(self, name: str) -> None:
        """Ends what is left in a scope and looks itself when it is empty. systemd learns that from a file watch: on a PC whose
        watches are used up, stopping a scope that has long emptied takes the whole STOP."""
        systemctl, env = ["systemctl", "--user"], surroundings()
        _, group, _ = await run([*systemctl, "show", name, "-p", "ControlGroup", "--value"], env=env)
        if not group.strip():
            return
        for signal, seconds in (("TERM", STOP), ("KILL", 2)):
            await run([*systemctl, "kill", f"--signal={signal}", name], env=env)
            for _ in range(seconds * 10):
                try:
                    if "populated 0" in Path(f"{CGROUPS}{group.strip()}/cgroup.events").read_text():
                        return
                except OSError:                 # the scope has gone with its last program
                    return
                await asyncio.sleep(0.1)

    async def end_unseen(self, term: str) -> None:
        """Closes it unless somebody looks at it now: tmux looks and closes in one step, and nobody can come in between."""
        await self.tmux("if-shell", "-F", "-t", f"={term}:", "#{==:#{session_attached},0}", f"kill-session -t ={term}")

    async def alone(self, row: dict) -> bool:
        """Whether nothing but its shell is left in it."""
        if self.scoped:
            _, out, _ = await run(["systemctl", "--user", "show", unit(row["id"]), "-p", "TasksCurrent", "--value"],
                                  env=surroundings())
            return out.strip() == "1"
        children = Path(f"/proc/{row['pid']}/task/{row['pid']}/children")
        return not (await asyncio.to_thread(children.read_text)).split()
