"""term.root.*: root terminals on a tmux server of their own (ui-terminal-files.md 1), which belongs to root and reads
only the config of /opt/vpc. The server and each terminal have a systemd scope of their own: vpc-root may start again
without ending them, and closing one ends everything that was started in it, also what left its shell.

In test mode (contracts 2) tmux really runs, as the own user, in state_dir and without a scope."""
import asyncio
import base64
import json
import os
import re
import secrets
import weakref
from pathlib import Path

from vpc import common
from vpc.common.files.names import JOINERS
from vpc.common.files.paths import shown
from vpc.common.protocol import VpcError

from ..runner import Runner
from .common import last, plain

CONF = Path(common.__file__).with_name("term.tmux.conf")
GOING = ("server exited", "lost server")        # said by a server that is just ending
# said when there is no server or no session. Anything else is a fault: the page forgets a terminal that is called gone
NOTHING = ("no server running", "(No such file or directory)", "no sessions", "no current target", *GOING)
MOST, IDLE, TEXT_MAX = 8, 1800, 3_500_000
STOP = 10                               # seconds that a program gets to end when its terminal is closed
# CLAUDE_CODE_TMUX_TRUECOLOR: else Claude Code draws with 256 colours inside tmux
LOGIN = ["/usr/bin/env", "-i", "HOME=/root", "USER=root", "LOGNAME=root", "SHELL=/bin/bash", "LANG=C.UTF-8",
         "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin", "TERM=tmux-256color",
         "COLORTERM=truecolor", "CLAUDE_CODE_TMUX_TRUECOLOR=1", "/bin/bash", "-l"]
FIELDS = ("session_name", "@meta", "session_created", "session_activity", "window_activity", "session_attached",
          "pane_dead", "pane_dead_status", "alternate_on", "mouse_any_flag", "pane_pid")
_ID = re.compile(r"t[0-9a-f]{8}")
_KEYS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")        # what a paste may not type: all but newline and tab
_MAKING: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()    # core -> its lock, so that `MOST` holds


def base(core) -> list[str]:
    return ["/usr/bin/tmux", "-u", "-S", core.config.term_socket, "-f", str(CONF)]


def unit(term: str) -> str:
    return f"vpcterm-{term}.scope"


def scope(name: str, version: int) -> list[str]:
    """OOMPolicy: when the kernel ends one program of it, the others go on; scopes know that since systemd 253."""
    more = ["-p", "OOMPolicy=continue"] if version >= 253 else []
    return ["/usr/bin/systemd-run", "--scope", "--collect", "--quiet", f"--unit={name.removesuffix('.scope')}",
            "-p", f"TimeoutStopSec={STOP}", *more, "--"]


async def _scope(core, name: str) -> list[str]:
    if core.config.record:
        return []
    found = re.match(r"systemd (\d+)", (await core.run(["systemctl", "--version"]))[1])
    return scope(name, int(found[1]) if found else 0)


async def _really(core, argv: list[str], input: str | None = None) -> tuple[int, str, str]:
    runner = Runner(core.config)
    runner.record = False                       # tmux runs in test mode too
    return await asyncio.to_thread(runner, argv, input, 20)


async def tmux(core, *args: str, input: str | None = None) -> str:
    rc, out, err = await _really(core, [*base(core), *args], input)
    if rc != 0 and err.startswith(("can't find ", "no such session", "no current target")):    # closed meanwhile
        raise VpcError("not_found", "That terminal has been closed.")
    if rc != 0:
        raise VpcError("failed", last(err, "The terminal does not answer."))
    return out


async def _server(core) -> None:
    if (await _really(core, [*base(core), "display-message", "-p", "#{pid}"]))[0] == 0:
        return
    start = [*await _scope(core, f"vpc-term-server-{secrets.token_hex(3)}.scope"), *base(core), "start-server"]
    rc, _, err = await _really(core, start)
    if rc != 0:
        raise VpcError("failed", last(err, "The terminals do not start."))


def _row(own: str, command: str, folder: str) -> dict | None:
    raw = dict(zip(FIELDS, own.split("\t")))
    if len(raw) != len(FIELDS) or not _ID.fullmatch(raw["session_name"]):
        return None
    try:
        meta = json.loads(base64.b64decode(raw["@meta"], validate=True))
        dead, status = raw["pane_dead"] == "1", raw["pane_dead_status"]
        return {"id": raw["session_name"], "title": str(meta["title"]), "root": True,
                "folder": folder or shown(meta["folder"]), "command": command,
                "created": int(raw["session_created"]), "dead": dead,
                "status": int(status) if dead and status.isdigit() else None, "viewers": int(raw["session_attached"]),
                "alternate_on": raw["alternate_on"] == "1", "mouse": raw["mouse_any_flag"] == "1",
                "pid": int(raw["pane_pid"]), "moved": max(int(raw["session_activity"]), int(raw["window_activity"]))}
    except (ValueError, KeyError, TypeError):
        return None                             # not one of ours


async def rows(core) -> list[dict]:
    """Every root terminal, the oldest first; none when the server does not run."""
    found = await _panes(core)
    if any(row["dead"] and row["status"] is None and os.path.exists(f"/proc/{row['pid']}") for row in found):
        # tmux 3.2a (Ubuntu 22.04) can lose the signal that a program has ended: it then does not say how until
        # another child of it ends. So one ends now.
        await _really(core, [*base(core), "run-shell", "true"])
        found = await _panes(core)
    return found


async def _panes(core) -> list[dict]:
    """tmux prints the names of programs and folders as they are, line breaks too, and anybody may have chosen them. So
    a mark that nobody can know beforehand stands around them: else a folder could be called like the row of a terminal
    that has ended."""
    if not os.path.exists(core.config.term_socket):
        return []
    mark = secrets.token_hex(16)
    own = "\t".join(f"#{{{name}}}" for name in FIELDS)
    line = f"{mark}{own}{mark}#{{pane_current_command}}{mark}#{{pane_current_path}}"
    rc, out, err = await _really(core, [*base(core), "list-panes", "-a", "-F", line])
    if rc != 0 and not any(said in err for said in NOTHING):
        raise VpcError("failed", last(err, "The terminal does not answer."))
    parts = out.split(mark)[1:] if rc == 0 else []
    found = [_row(own, command, folder.removesuffix("\n"))
             for own, command, folder in zip(parts[::3], parts[1::3], parts[2::3])]
    return sorted((row for row in found if row), key=lambda row: (row["created"], row["id"]))


async def find(core, term: str) -> dict:
    for row in await rows(core):
        if row["id"] == term:
            return row
    raise VpcError("not_found", "That terminal has been closed.")


def _meta(title: str, folder: str) -> str:
    return base64.b64encode(json.dumps({"title": title, "folder": folder, "root": True}).encode()).decode()


def _title(folder: str) -> str:
    """The folder's own name as one line that can be seen, as for his own terminals: it may be called anything."""
    name = shown(os.path.basename(folder.rstrip("/")))
    return "".join(c if c.isprintable() or c in JOINERS else " " for c in name).strip()[:60] or "/"


async def new(rctx, args: dict, secret: dict) -> dict:
    core, folder, title = rctx.core, args.get("folder") or "/root", args.get("title")
    title = plain(title, "The title", 60) if title else _title(folder)
    if not await asyncio.to_thread(lambda: os.path.isdir(folder) and os.access(folder, os.X_OK)):
        raise VpcError("not_found", "That folder is not there.")     # tmux would start somewhere else and say nothing
    term = f"t{secrets.token_hex(4)}"
    # several words after the options are run as they are, without a shell. The folder goes through `env -C`: in -c tmux
    # reads it as a format. A / closes it, else a `;` at its end would end the command of tmux
    where = folder.rstrip("/") + "/"
    async with _MAKING.setdefault(core, asyncio.Lock()):
        if len(await rows(core)) >= MOST:
            raise VpcError("busy", f"There are {MOST} root terminals already. Close one first.")
        for again in (True, True, False):
            await _server(core)                 # a new one gets its scope here, not from `new-session`
            try:
                await tmux(core, "new-session", "-d", "-s", term, "-x", str(args["cols"]), "-y", str(args["rows"]),
                           "-c", "/", "/usr/bin/env", "-C", where, *await _scope(core, unit(term)), *LOGIN,
                           ";", "set-option", "-t", term, "remain-on-exit", "on",
                           ";", "set-option", "-t", term, "@meta", _meta(title, folder))
                break
            except VpcError as error:
                if not again or not any(said in error.msg for said in GOING):
                    raise
    return {"id": term}


async def attach(rctx, args: dict, secret: dict) -> dict:
    row = await find(rctx.core, args["id"])
    return {"attach": rctx.ticket("term.root", {"id": row["id"]}, 30)}


async def history(rctx, args: dict, secret: dict) -> dict:
    """What has scrolled away and the present screen, without colours."""
    row = await find(rctx.core, args["id"])
    out = await tmux(rctx.core, "capture-pane", "-p", "-J", "-t", f"={row['id']}:", "-S", f"-{args['lines']}")
    lines, room = [line.rstrip(" ") for line in out.rstrip(" \n").split("\n")], TEXT_MAX
    for number, line in enumerate(reversed(lines)):
        # it has to fit into one message of the socket, where one emoji takes twelve bytes; the newest lines count
        room -= len(json.dumps(line))
        if room < 0:
            return {"text": "\n".join(lines[-number:]) if number else line[-TEXT_MAX // 12:]}
    return {"text": "\n".join(lines)}


async def paste(rctx, args: dict, secret: dict) -> None:
    """Without control characters: a text from anywhere may hold keys, and the end of a paste, too."""
    row, name = await find(rctx.core, args["id"]), f"vpc-{secrets.token_hex(4)}"
    text = _KEYS.sub("", args["text"].replace("\r\n", "\n").replace("\r", "\n"))
    if not text:
        return
    target = f"={row['id']}:"
    await tmux(rctx.core, "load-buffer", "-b", name, "-", input=text)
    try:
        # tmux 3.2a dies of a paste into a pane that has ended, and every terminal with it. So the server itself looks
        # and pastes in one go, and none can end in between.
        said = await tmux(rctx.core, "if-shell", "-F", "-t", target, "#{pane_dead}",
                          f"delete-buffer -b {name} ; display-message -p ended",
                          f"paste-buffer -d -p -b {name} -t {target}")
    except VpcError:
        await _really(rctx.core, [*base(rctx.core), "delete-buffer", "-b", name])
        raise
    if said.strip():
        raise VpcError("refused", "That terminal has ended.")


async def rename(rctx, args: dict, secret: dict) -> None:
    row, title = await find(rctx.core, args["id"]), plain(args["title"], "The title", 60)
    await tmux(rctx.core, "set-option", "-t", row["id"], "@meta", _meta(title, row["folder"]))


async def end(core, term: str) -> None:
    """Goes on to its end also when whoever asked is cut off (the lock, a lost line): what stayed in the scope would be
    a root program that nobody sees."""
    await asyncio.shield(core.spawn(_end(core, term)))


async def _end(core, term: str) -> None:
    """The session, and then its scope: what a program put into a session of its own lives on without its terminal."""
    rc, _, err = await _really(core, [*base(core), "kill-session", "-t", f"={term}"])
    if rc != 0 and any(row["id"] == term for row in await rows(core)):     # else: somebody else was faster
        raise VpcError("failed", last(err, "The terminal does not answer."))
    rc, _, err = await core.run(["systemctl", "stop", unit(term)], timeout=110)
    if rc not in (0, 5):                        # 5: not loaded, there was nothing left in it
        raise VpcError("failed", last(err, "Something that was started there still runs."))


async def close(rctx, args: dict, secret: dict) -> None:
    """`everything` or not: of a root terminal nothing may stay behind."""
    await end(rctx.core, (await find(rctx.core, args["id"]))["id"])


async def listed(rctx) -> list[dict]:
    """The read `terms`: rows as in the topic of that name."""
    names = ("id", "title", "root", "folder", "command", "created", "dead", "status", "viewers")
    return [{name: row[name] for name in names} for row in await rows(rctx.core)]
