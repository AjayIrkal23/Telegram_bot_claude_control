"""Claude Remote Control sessions, one detached tmux session per project folder.

All sessions live on a dedicated tmux server (socket `-L claude-rc`) so they never mix with
the user's own tmux. `remain-on-exit` keeps a crashed pane's output readable (shown as dead).
The environment of a terminal: terminal_env.py. What claude shows and asks: claude_code.py.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import secrets
import shlex
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import claude_code
from claude_code import PICKERS, RC_URL_RE, URL_RE, picker_key, trust  # noqa: F401 - names that others find here
from processes import alone, descendants as _descendants, drop, signal_all as _signal  # noqa: F401 - _descendants: for the tests
from processes import started as _started, wait_gone as _wait_gone, with_children as _with_children  # noqa: F401 - _started too
from terminal_env import base_path as _base_path, in_login_shell, login_env  # noqa: F401 - the same

SOCKET = os.environ.get("CLAUDE_RC_SOCKET") or "claude-rc"   # another one only in tests
# stop(): claude gives its chats 30 s, then calls the API (stop-work, mark offline): ~40 s worst case
GRACE, TERM_GRACE = 60.0, 15.0
# the tmux server keeps the env of whoever started it for good: never hand it the bot's .env secrets
TMUX_ENV = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "PATH", "XDG_RUNTIME_DIR")
TMUX_WAIT = 20   # seconds for one tmux command: a server that is stuck must not hold the chat for good
MISSING = "tmux is not installed on this PC."
# what stands in the answer when there simply is no session; any other refusal is a fault and is said
GOING = "server exited", "lost server"
NOTHING = ("no server running", "(No such file or directory)", *GOING, "no sessions", "no current target", MISSING)


@dataclass
class Session:
    name: str      # tmux session name
    folder: str    # project folder (absolute path)
    dead: bool     # claude process exited
    since: int = field(default=0, compare=False)              # when it was started
    interactive: bool = field(default=False, compare=False)   # the TUI of a resumed chat
    stopping: bool = field(default=False, compare=False)      # somebody is stopping it, in the chat or in the app


def tmux_name(project: str) -> str:
    """tmux forbids '.' and ':' in session names; keep it readable and unique enough."""
    return "rc-" + re.sub(r"[^A-Za-z0-9_-]+", "_", project)[:58]   # with "x1:" in front it fits Telegram's 64-byte callback


async def _tmux(*args: str) -> tuple[int, str]:
    # -u: without a UTF-8 locale (a service that the system starts) tmux prints "_" for tabs and for claude's ❯ and …
    try:
        p = await asyncio.create_subprocess_exec("tmux", "-u", "-L", SOCKET, *args,
                                                 env={k: v for k, v in os.environ.items() if k in TMUX_ENV}, stdin=asyncio.subprocess.DEVNULL,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    except FileNotFoundError:
        return 127, MISSING
    try:
        out, _ = await asyncio.wait_for(p.communicate(), TMUX_WAIT)
    except asyncio.TimeoutError:
        raise RuntimeError("tmux on this PC does not answer.") from None
    finally:
        drop(p)
    return p.returncode or 0, out.decode(errors="replace")


async def new_session(name: str, folder: str, command: list[str], *then: str) -> tuple[int, str]:
    """A window for `command` that nobody looks at. The tmux server ends with its last session: one that is on its way out
    when this comes takes nothing any more, so a new one is asked for."""
    for _ in range(3):
        code, out = await _tmux("new-session", "-d", "-s", name, "-c", folder, "-x", "220", "-y", "50", shlex.join(command),
                                ";", "set-option", "-t", name, "remain-on-exit", "on", *then)
        if not code or not any(said in out for said in GOING):
            break
    return code, out


def first_pane(name: str) -> str:
    """claude's pane in the session `name`. He may attach and split or open windows, and the active one is any of them."""
    return f"={name}:^.{{top-left}}"


def lock_file(what: str) -> Path:
    """The file for one at a time (processes.alone) over the chat and the app: beside tmux's socket."""
    return Path(f"/tmp/tmux-{os.getuid()}") / f"{SOCKET}.{what}.lock"


async def list_sessions() -> list[Session]:
    # @folder is ours (start()): tmux before 3.3 does not know pane_start_path, which sessions from before 2026-12-23 still need
    # tmux prints a folder's name as it is, line breaks too: a mark that nobody can know beforehand stands around it,
    # else a folder could be called like the row of another session
    mark = secrets.token_hex(16)
    code, out = await _tmux("list-panes", "-a", "-F",
                            "#{session_name}\t#{pane_dead}\t#{session_created}\t#{@interactive}\t#{@stopping}"
                            f"{mark}#{{?@folder,#{{@folder}},#{{pane_start_path}}}}{mark}")
    if code:
        if any(said in out for said in NOTHING):
            return []
        raise RuntimeError(f"tmux: {out.strip()[-300:]}")   # "no sessions" would be a lie: they may well be running
    parts, found = out.split(mark), {}
    for own, folder in zip(parts[::2], parts[1::2]):
        name, dead, since, interactive, asked = own.removeprefix("\n").split("\t")
        if name.startswith("rc-") and folder and name not in found:   # the first pane of a session is claude's
            # older than a stop takes: that stop died in the middle; in the future: the clock has been set back since
            stopping = dead != "1" and 0 <= time.time() - int(asked or 0) < GRACE + TERM_GRACE
            found[name] = Session(name, os.path.normpath(folder), dead == "1", int(since), interactive == "1", stopping)
    return list(found.values())


async def running() -> int | None:
    """How many sessions run. None: tmux refuses; the card and page of a PC have to stay then, without the number."""
    try:
        return sum(not s.dead for s in await list_sessions())
    except RuntimeError:
        return None


def link(s: Session, screen: str) -> str | None:
    """The claude.ai link of a session, as far as its screen still has it."""
    found = [] if s.dead else (RC_URL_RE if s.interactive else URL_RE).findall(screen)
    return found[-1].rstrip(".,)") if found else None


async def links(found: list[Session]) -> dict[str, str | None]:
    """The link of every session that runs, with one look at tmux for all of them. A session that goes meanwhile ends that
    line of commands, and the look goes on behind it."""
    left, seen = [s for s in found if not s.dead], {}
    while left:
        mark = secrets.token_hex(16)
        _, out = await _tmux(*[part for s in left for part in ("capture-pane", "-p", "-J", "-t", first_pane(s.name), "-S", "-200", ";",
                                                               "display-message", "-p", mark, ";")][:-1])
        screens = out.split(mark)[:-1]
        seen |= {s.name: link(s, screen) for s, screen in zip(left, screens)}
        left = left[len(screens) + 1:]
    return seen


async def find(folder: Path) -> Session | None:
    return next((s for s in await list_sessions() if s.folder == str(folder)), None)


async def start(folder: Path, command: list[str], interactive: bool = False) -> Session:
    """Start `command` (claude remote-control …) in `folder`; an existing session for it is reused.
    `interactive`: command is the claude TUI (a resumed chat), which stop() must Ctrl-C twice."""
    if not (folder.is_dir() and os.access(folder, os.X_OK)):  # tmux would start in the home folder, under this project's name
        raise RuntimeError(f"The folder {folder.name} is not there any more, or it is closed.")
    claude_code.refuse_unreadable(folder)
    if (s := await find(folder)) and not s.dead:
        if s.stopping:
            raise RuntimeError(f"The session of {folder.name} is being stopped. Try again when it has ended.")
        return s
    if s:  # an ended one makes way, only while it is still ended: the same tap elsewhere may just have replaced it
        await clear([s.name])
    name = s.name if s else tmux_name(folder.name)
    # tmux expands #(…) formats in -c (a folder named "#(cmd)" would run cmd): '##' is a literal '#';
    # the trailing '/' stops a folder name ending in ';' from being read as a tmux command separator.
    # A style (#[…]) cannot be escaped: tmux takes the home folder then, so `env` goes where claude has to be
    start_dir = str(folder).replace("#", "##") + "/"
    for _ in range(2):
        code, out = await new_session(name, start_dir, ["env", "-C", str(folder), *command],
                                      ";", "set-option", "-t", name, "@folder", f"{folder}/",
                                      *([";", "set-option", "-t", name, "@interactive", "1"] if interactive else []))
        if not code:
            return Session(name, str(folder), False, interactive=interactive)
        if "duplicate session" not in out:
            break
        if (s := await find(folder)) and not s.dead:  # a concurrent tap started it first
            return s
        # another folder maps to the same name ("a.b" / "a_b"): make ours unique
        name = tmux_name(folder.name)[:53] + "-" + hashlib.sha1(str(folder).encode()).hexdigest()[:6]
    raise RuntimeError(out.strip() or f"tmux exited {code}")


async def output(name: str, lines: int = 200) -> str:
    _, out = await _tmux("capture-pane", "-p", "-J", "-t", first_pane(name), "-S", f"-{lines}")
    return out


async def tail(name: str, lines: int = 25) -> str:
    """Last `lines` non-blank lines of the pane. A dead pane's error sits on row 1 and tmux's
    "Pane is dead" on the last row, with the empty rest of the screen in between."""
    return "\n".join([ln for ln in (await output(name)).splitlines() if ln.strip()][-lines:])


async def wait_for_url(name: str, timeout: float = 30.0, pattern: re.Pattern = URL_RE) -> str | None:
    """The link that the session `name` prints, with its questions answered (claude_code.wait_for_url)."""
    return await claude_code.wait_for_url(_tmux, first_pane(name), timeout, pattern)


async def stop(name: str) -> None:
    """Ctrl-C (claude reads it as a key and shuts down cleanly: ends its chats, then marks itself
    offline on claude.ai), wait until it and everything it started are gone, SIGTERM whatever is left
    (MCP servers that ignore it all), and only then kill the tmux session: its SIGHUP makes claude
    exit at once, before the offline call — that is what left chats showing online.
    The interactive TUI (resumed chats) only arms on the 1st Ctrl-C ("press again to exit"): send a 2nd.
    Who comes second joins: it waits, and then finds the session gone. When the first one has died in the middle, it goes
    on from there: `@stopping` says when claude got its Ctrl-C, and it never gets another one meanwhile."""
    _, sid = await _tmux("display-message", "-p", "-t", f"={name}:", "#{session_id}")
    if not re.fullmatch(r"\$\d+", sid := sid.strip()):
        return
    async with alone(lock_file(f"stop{sid[1:]}")):  # by its id from here on: under this name a new one may have started since
        code, info = await _tmux("list-panes", "-s", "-t", sid, "-F", "#{pane_id},#{pane_pid},#{pane_dead},#{@interactive},#{@stopping}")
        if code:
            return
        pane, pid, dead, interactive, since = info.splitlines()[0].split(",")   # the first pane is claude's, whatever he has split
        if pid.isdigit() and dead != "1":  # a dead pane's pid may already belong to an unrelated process
            snapshot, waited = _with_children(int(pid)), time.time() - int(since or 0)
            if not 0 <= waited <= GRACE:
                waited = 0
                await _tmux("set-option", "-t", f"{sid}:", "@stopping", str(int(time.time())), ";", "send-keys", "-t", pane, "C-c")
                if interactive == "1":
                    await asyncio.sleep(0.3)
                    await _tmux("send-keys", "-t", pane, "C-c")
            if not await _wait_gone(snapshot, GRACE - waited):
                _signal(snapshot, signal.SIGTERM)
                await _wait_gone(snapshot, TERM_GRACE)
        await _tmux("kill-session", "-t", sid)


async def clear(names: list[str]) -> None:
    """Takes those of `names` off the list whose claude has ended. tmux looks and removes in one step, so one that was
    started anew a moment ago stays. The name stands in a tmux command here, and a folder name can forge a row."""
    for s in await list_sessions():
        if s.dead and s.name in names and re.fullmatch(r"rc-[A-Za-z0-9_-]+", s.name):
            await _tmux("if-shell", "-F", "-t", first_pane(s.name), "#{pane_dead}", f"kill-session -t '={s.name}'")


async def stop_all() -> None:
    found = await list_sessions()
    # one that fails must not cut off the others, which are still waiting for claude to end
    for s, result in zip(found, await asyncio.gather(*(stop(s.name) for s in found), return_exceptions=True)):
        if isinstance(result, BaseException):
            print(f"{s.name} was not stopped: {result}", file=sys.stderr)


if __name__ == "__main__" and sys.argv[1:] == ["shutdown"]:
    # ExecStop of the service. Bot restarts must keep sessions running (KillMode=process); at
    # reboot/poweroff stop them cleanly first, else systemd's final SIGTERM/SIGKILL leaves chats online.
    state = subprocess.run(["systemctl", "is-system-running"], capture_output=True, text=True).stdout.strip()
    if state == "stopping":
        asyncio.run(stop_all())
