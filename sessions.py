"""Claude Remote Control sessions, one detached tmux session per project folder.

All sessions live on a dedicated tmux server (socket `-L claude-rc`) so they never mix with
the user's own tmux. `remain-on-exit` keeps a crashed pane's output readable (shown as dead).
"""
from __future__ import annotations

import asyncio
import fcntl
import hashlib
import json
import os
import pwd
import re
import secrets
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

SOCKET = os.environ.get("CLAUDE_RC_SOCKET") or "claude-rc"   # another one only in tests
URL_RE = re.compile(r"https://claude\.ai/code\S*")
# a resumed chat first redraws its history (which may quote claude.ai/code links): only the status line counts
RC_URL_RE = re.compile(r"remote-control is active.*?(https://claude\.ai/code/\S+)")
RC_WINDOW_RE = re.compile(r"available in the Claude mobile app and at (https://claude\.ai/code/\S+)")
# claude ≥2.1.294 remote-control in an untrusted folder waits here (older versions exited "Workspace not trusted")
TRUST_PROMPT_RE = re.compile(r"^Trust .+\? \[y/N\]\s*$")
# claude ≥2.1.33x: resuming a chat started under another login stops at two pickers before it starts:
# "This session belongs to another account" (Exit / Change login / Copy to <current login> and continue),
# then "Copy this session to <login>?" (Continue / ❯ Go Back). Title → the option the bot picks: the copy
# runs on the current login, the original stays with the account that started it.
PICKERS = (("This session belongs to another account", lambda opt: opt.startswith("Copy to ")),
           ("Copy this session to ", lambda opt: opt == "Continue"))
COPY_SETTLES = 8   # polls (4 s) without a link after the copy: older versions show it by themselves


def picker_key(lines: list[str]) -> str | None:
    """The key that moves a known picker (PICKERS) one step to its answer: Up / Down toward it, Enter on
    it. Only when the picker's "enter to confirm" footer (its case changes between versions) is the LAST
    non-blank line (a picker quoted in a redrawn chat never is); the newest title on screen wins; an
    unknown layout gets no key."""
    if not lines or "enter to confirm" not in lines[-1].lower():
        return None
    window = lines[-15:]
    found = [(i, wanted) for i, ln in enumerate(window) for title, wanted in PICKERS if title in ln]
    if not found:
        return None
    top, wanted = found[-1]
    opts = [ln.strip() for ln in window[top + 1:-1]]
    cursor = next((i for i, o in enumerate(opts) if o.startswith("❯")), None)
    target = next((i for i, o in enumerate(opts) if wanted(o.removeprefix("❯").strip())), None)
    if cursor is None or target is None:
        return None
    return "Enter" if cursor == target else "Up" if target < cursor else "Down"
# stop(): claude gives its chats 30 s, then calls the API (stop-work, mark offline): ~40 s worst case
GRACE, TERM_GRACE = 60.0, 15.0
# the tmux server keeps the env of whoever started it for good: never hand it the bot's .env secrets
TMUX_ENV = ("HOME", "USER", "LOGNAME", "SHELL", "LANG", "PATH", "XDG_RUNTIME_DIR")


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


def _base_path() -> str:
    """PATH as a desktop login gets it from PAM (/etc/environment: includes /snap/bin)."""
    try:
        for line in Path("/etc/environment").read_text().splitlines():
            if line.startswith("PATH="):
                return line[5:].strip().strip('"')
    except OSError:
        pass
    return "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin"


def login_env() -> dict[str, str]:
    """What a login at this PC has before its rc files run, and nothing of the calling program: its own secrets
    (the bot's .env: TELEGRAM_BOT_TOKEN …) never get in. The terminals of the app start with it too (vpc/agent/term)."""
    env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "LANG") if k in os.environ}
    env["SHELL"] = os.environ.get("SHELL") or pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh"
    runtime = Path(f"/run/user/{os.getuid()}")
    if runtime.is_dir():  # while logged in, or lingering: keyring (gh auth) / dbus
        env["XDG_RUNTIME_DIR"] = str(runtime)
        if (runtime / "bus").exists():
            env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={runtime}/bus"
        if (runtime / "wayland-0").exists():  # desktop logged in: headed browsers etc. open on it, as from a terminal
            env["WAYLAND_DISPLAY"] = "wayland-0"
            if Path("/tmp/.X11-unix/X0").exists():
                env["DISPLAY"] = ":0"
                if auth := sorted(runtime.glob(".mutter-Xwaylandauth.*")):
                    env["XAUTHORITY"] = str(auth[-1])
    return env | {"TERM": "tmux-256color", "COLORTERM": "truecolor", "PATH": _base_path()}  # rc files add the rest


def in_login_shell(command: list[str]) -> list[str]:
    """`command` as if typed in the user's terminal: a fresh login + interactive shell gives the full
    PATH (nvm's npx for MCP servers, go, brew …) and aliases (`claude` = LEAN_CTX_AGENT=1 BASH_ENV=… claude).
    It starts from login_env(), not from the environment of the bot."""
    env = login_env()
    return ["env", "-i", *(f"{k}={v}" for k, v in env.items()), env["SHELL"], "-lic", shlex.join(command)]


async def _tmux(*args: str) -> tuple[int, str]:
    # -u: without a UTF-8 locale (a call through ssh) tmux prints "_" for tabs and for claude's ❯ and …
    p = await asyncio.create_subprocess_exec("tmux", "-u", "-L", SOCKET, *args,
                                             env={k: v for k, v in os.environ.items() if k in TMUX_ENV},
                                             stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    out, _ = await p.communicate()
    return p.returncode or 0, out.decode(errors="replace")


async def list_sessions() -> list[Session]:
    # @folder is ours (start()): tmux before 3.3 does not know pane_start_path, which sessions from before 2026-12-23 still need
    # tmux prints a folder's name as it is, line breaks too: a mark that nobody can know beforehand stands around it,
    # else a folder could be called like the row of another session
    mark = secrets.token_hex(16)
    code, out = await _tmux("list-panes", "-a", "-F",
                            "#{session_name}\t#{pane_dead}\t#{session_created}\t#{@interactive}\t#{@stopping}"
                            f"{mark}#{{?@folder,#{{@folder}},#{{pane_start_path}}}}{mark}")
    if code:  # no server running = no sessions
        return []
    parts = out.split(mark)
    found = []
    for own, folder in zip(parts[::2], parts[1::2]):
        name, dead, since, interactive, asked = own.removeprefix("\n").split("\t")
        if name.startswith("rc-") and folder:
            stopping = dead != "1" and time.time() - int(asked or 0) < GRACE + TERM_GRACE  # older: that stop died in the middle
            found.append(Session(name, os.path.normpath(folder), dead == "1", int(since), interactive == "1", stopping))
    return found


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
        _, out = await _tmux(*[part for s in left for part in ("capture-pane", "-p", "-J", "-t", f"={s.name}:", "-S", "-200", ";",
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
    if (s := await find(folder)) and not s.dead:
        return s
    if s:  # dead leftover: replace it
        await _tmux("kill-session", "-t", f"={s.name}")
    name = s.name if s else tmux_name(folder.name)
    # tmux expands #(…) formats in -c (a folder named "#(cmd)" would run cmd): '##' is a literal '#';
    # the trailing '/' stops a folder name ending in ';' from being read as a tmux command separator
    start_dir = str(folder).replace("#", "##") + "/"
    for _ in range(2):
        code, out = await _tmux("new-session", "-d", "-s", name, "-c", start_dir, "-x", "220", "-y", "50",
                                shlex.join(command), ";", "set-option", "-t", name, "remain-on-exit", "on",
                                ";", "set-option", "-t", name, "@folder", f"{folder}/",
                                *([";", "set-option", "-t", name, "@interactive", "1"] if interactive else []))
        if not code:
            return Session(name, str(folder), False)
        if "duplicate session" not in out:
            break
        if (s := await find(folder)) and not s.dead:  # a concurrent tap started it first
            return s
        # another folder maps to the same name ("a.b" / "a_b"): make ours unique
        name = tmux_name(folder.name)[:53] + "-" + hashlib.sha1(str(folder).encode()).hexdigest()[:6]
    raise RuntimeError(out.strip() or f"tmux exited {code}")


async def output(name: str, lines: int = 200) -> str:
    _, out = await _tmux("capture-pane", "-p", "-J", "-t", f"={name}:", "-S", f"-{lines}")  # pane target needs ':'
    return out


async def tail(name: str, lines: int = 25) -> str:
    """Last `lines` non-blank lines of the pane. A dead pane's error sits on row 1 and tmux's
    "Pane is dead" on the last row, with the empty rest of the screen in between."""
    return "\n".join([ln for ln in (await output(name)).splitlines() if ln.strip()][-lines:])


async def wait_for_url(name: str, timeout: float = 30.0, pattern: re.Pattern = URL_RE) -> str | None:
    """The claude.ai/code link the session prints (the last `pattern` match), if it shows up within
    `timeout` seconds (None at once if claude exits or the session is gone — a dead pane's error stays
    readable via output()). A `Trust <dir>? [y/N]` prompt on the last line is answered y: tapping the
    folder is the consent (a prompt quoted in a resumed chat's history is never the last line). The
    other-account pickers (PICKERS) are answered one key per poll by picker_key(). The copy that they make
    starts without Remote Control (claude 2.1.356 drops the flag), so it is typed once the chat is open."""
    copied: int | None = None   # polls since the last picker; None: there was none, or the command is typed
    typed = False
    for _ in range(int(timeout * 2)):
        screen = await output(name)
        if found := pattern.findall(screen):
            return found[-1].rstrip(".,)")
        lines = [ln for ln in screen.splitlines() if ln.strip()]
        if lines and TRUST_PROMPT_RE.match(lines[-1]):
            await _tmux("send-keys", "-t", f"={name}:", "y", "Enter")
        if key := picker_key(lines):
            await _tmux("send-keys", "-t", f"={name}:", key)
            copied = 0
        elif copied is not None:
            copied += 1
            if copied >= COPY_SETTLES and any(ln.strip() == "❯" for ln in lines[-6:]):  # the empty input line
                await _tmux("send-keys", "-t", f"={name}:", "-l", "/remote-control")  # a name behind it is sent as a message
                await asyncio.sleep(0.5)
                await _tmux("send-keys", "-t", f"={name}:", "Enter")
                copied, typed = None, True
        if typed and lines and "esc to close" in lines[-1].lower() and (found := RC_WINDOW_RE.findall(screen)):
            await _tmux("send-keys", "-t", f"={name}:", "Escape")   # it was on already: a window with the link
            return found[-1].rstrip(".,)")
        code, dead = await _tmux("display-message", "-p", "-t", f"={name}:", "#{pane_dead}")
        if code or dead.strip() == "1":
            return None
        await asyncio.sleep(0.5)
    return None


def trust(folder: Path, config: Path = Path.home() / ".claude.json", retries: int = 5) -> None:
    """Accept Claude's workspace-trust dialog for `folder` — what running `claude` there once does.
    Without projects[<folder>].hasTrustDialogAccepted in ~/.claude.json the resumed TUI opens its trust
    dialog and `claude remote-control` asks `Trust …? [y/N]` (wait_for_url answers that one). No-op if
    already trusted.

    Running claude processes rewrite ~/.claude.json too, so: write atomically (unique tmp + rename), then
    re-read to confirm our key survived; retry if another writer raced us or the file was mid-write.
    ponytail: read-modify-write, a claude save landing in the same few ms is lost; a lock claude honours doesn't exist."""
    key = str(folder)
    for attempt in range(retries + 1):  # the last pass only verifies
        try:
            data = json.loads(config.read_text()) if config.exists() else {}
        except (json.JSONDecodeError, UnicodeDecodeError):  # half-written by claude, or corrupt: never overwrite it
            time.sleep(0.2 * (attempt + 1))
            continue
        entry = data.setdefault("projects", {}).setdefault(key, {})
        if entry.get("hasTrustDialogAccepted") is True:
            return
        if attempt == retries:
            break
        entry["hasTrustDialogAccepted"] = True
        mode = config.stat().st_mode & 0o777 if config.exists() else 0o600
        fd, tmp = tempfile.mkstemp(dir=config.parent, prefix=f".{config.name}.rc-bot-", suffix=".tmp")  # 0600
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=2)
            os.chmod(tmp, mode)
            os.replace(tmp, config)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        time.sleep(0.1)  # loop re-reads: confirms the key survived any concurrent claude save
    raise RuntimeError(f"could not mark {key} as trusted in {config}")


def _descendants(pid: int) -> list[int]:
    """All live descendant pids of `pid` (children first found, deepest last), read from /proc."""
    kids: dict[int, list[int]] = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text().rsplit(")", 1)[1].split()
            kids.setdefault(int(fields[1]), []).append(int(stat.parent.name))
        except (OSError, IndexError, ValueError):
            continue
    out, todo = [], [pid]
    while todo:
        for c in kids.get(todo.pop(), []):
            out.append(c)
            todo.append(c)
    return out


def _started(pid: int) -> str | None:
    """Start time of `pid` (/proc stat field 22), None if gone: tells a live process from a reused pid. An ended
    process that its parent has not collected is gone too: tmux 3.2 leaves some, and stop() waited for them."""
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return None if fields[0] == "Z" else fields[19]
    except (OSError, IndexError):
        return None


def _alive(snapshot: dict[int, str | None]) -> list[int]:
    return [p for p, t in snapshot.items() if t is not None and _started(p) == t]


async def _wait_gone(snapshot: dict[int, str | None], seconds: float) -> bool:
    for _ in range(int(seconds * 2)):
        if not _alive(snapshot):
            return True
        await asyncio.sleep(0.5)
    return not _alive(snapshot)


def _with_children(pid: int) -> dict[int, str | None]:
    return {p: _started(p) for p in (pid, *_descendants(pid))}


def _signal(snapshot: dict[int, str | None], number: int) -> None:
    for p in _alive(snapshot):
        try:
            os.kill(p, number)
        except ProcessLookupError:
            pass


async def end(name: str) -> None:
    """Ends a login (account.py, github.py) at once and with everything it started: tmux only hangs up, and what ignores
    that would stay for good. A session of claude is ended with stop()."""
    _, info = await _tmux("display-message", "-p", "-t", f"={name}:", "#{pane_pid} #{pane_dead}")
    pid, dead = (info.split() + ["", ""])[:2]
    left = _with_children(int(pid)) if pid.isdigit() and dead == "0" else {}
    await _tmux("kill-session", "-t", f"={name}")
    for number in (signal.SIGTERM, signal.SIGKILL):
        if await _wait_gone(left, 1):
            return
        _signal(left, number)


@asynccontextmanager
async def _alone(sid: str):
    """One at a time for the session with this id ("$3"), over all processes: the chat and the app both stop with this module.
    The lock goes with the process that holds it, however that one ends. Its empty file beside tmux's socket stays: with a new
    file under the same name, a second one could get in."""
    with open(f"/tmp/tmux-{os.getuid()}/{SOCKET}.stop{sid[1:]}", "w") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                await asyncio.sleep(0.2)
        yield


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
    async with _alone(sid):  # by its id from here on: under the same name a new one may have been started since
        code, info = await _tmux("display-message", "-p", "-t", f"{sid}:", "#{pane_pid},#{pane_dead},#{@interactive},#{@stopping}")
        if code:
            return
        pid, dead, interactive, since = info.strip().split(",")
        if pid.isdigit() and dead != "1":  # a dead pane's pid may already belong to an unrelated process
            snapshot, waited = _with_children(int(pid)), time.time() - int(since or 0)
            if not 0 <= waited <= GRACE:
                waited = 0
                await _tmux("set-option", "-t", f"{sid}:", "@stopping", str(int(time.time())), ";", "send-keys", "-t", f"{sid}:", "C-c")
                if interactive == "1":
                    await asyncio.sleep(0.3)
                    await _tmux("send-keys", "-t", f"{sid}:", "C-c")
            if not await _wait_gone(snapshot, GRACE - waited):
                _signal(snapshot, signal.SIGTERM)
                await _wait_gone(snapshot, TERM_GRACE)
        await _tmux("kill-session", "-t", sid)


async def clear(names: list[str]) -> None:
    """Takes those of `names` off the list whose claude has ended. tmux looks and removes in one step, so one that was
    started anew a moment ago stays. The name stands in a tmux command here, and a folder name can forge a row."""
    for s in await list_sessions():
        if s.dead and s.name in names and re.fullmatch(r"rc-[A-Za-z0-9_-]+", s.name):
            await _tmux("if-shell", "-F", "-t", f"={s.name}:", "#{pane_dead}", f"kill-session -t '={s.name}'")


async def stop_all() -> None:
    await asyncio.gather(*(stop(s.name) for s in await list_sessions()))


if __name__ == "__main__" and sys.argv[1:] == ["shutdown"]:
    # ExecStop of the service. Bot restarts must keep sessions running (KillMode=process); at
    # reboot/poweroff stop them cleanly first, else systemd's final SIGTERM/SIGKILL leaves chats online.
    state = subprocess.run(["systemctl", "is-system-running"], capture_output=True, text=True).stdout.strip()
    if state == "stopping":
        asyncio.run(stop_all())
