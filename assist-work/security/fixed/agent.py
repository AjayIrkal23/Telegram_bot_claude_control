"""What one PC does for the bot: every action as plain JSON in and out.

The bot calls OPS[...] directly for the PC it runs on. For the other PC `pcs.py` starts `python agent.py` there through ssh: it reads one
{"op": ..., "args": {...}} from stdin and prints {"ok": result} or {"error": text} as its last line. Only the functions in OPS can be called.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import shlex
import sys
import time
from dataclasses import asdict
from pathlib import Path

import account
import chatfiles
import github as gh
import sessions
from history import list_chats
from projects import list_projects, resolve_project

URL_WAIT = 30  # seconds a start waits for claude to print its link
APP_WAIT = {"page": 2, "speed": 60, "chat_files": 1800}  # seconds for a request to the app: every page of a PC waits for the first one


def roots() -> list[Path]:
    """The folders whose direct children are the projects: PROJECTS_ROOT, several with `:` between them."""
    return [Path(p) for p in (os.environ.get("PROJECTS_ROOT") or str(Path.home() / "CODE_FILES")).split(":") if p]


def claude_cmd() -> list[str]:
    """--spawn preset: without it the first run of each project stops at an interactive "same-dir or worktree?" prompt.
    No --no-create-session-in-dir: the server pre-creates one chat session, so there is something to type in at once."""
    return shlex.split(os.environ.get("CLAUDE_CMD") or "claude remote-control --spawn same-dir")


def resume_cmd(chat_id: str, name: str) -> list[str]:
    """claude_cmd()'s flags (--permission-mode …) on the interactive claude with Remote Control on:
    `remote-control` and its --spawn only apply to the standalone server."""
    program, *flags = claude_cmd()
    args, it = [], iter(flags)
    for a in it:
        if a == "--spawn":
            next(it, None)
        elif a != "remote-control" and not a.startswith("--spawn="):
            args.append(a)
    return [program, *args, "--resume", chat_id, f"--remote-control={name}"]


async def info() -> dict:
    """What the card of this PC shows. An answer at all means that the PC is online."""
    memory = {k: int(v.split()[0]) for k, v in (ln.split(":") for ln in Path("/proc/meminfo").read_text().splitlines())}
    login = account.current()
    return {"account": login, "logged_in": login != account.LOGGED_OUT, "github": await gh.user(3),
            "sessions": sum(not s.dead for s in await sessions.list_sessions()),
            "free_gb": round(memory["MemAvailable"] / 1048576), "total_gb": round(memory["MemTotal"] / 1048576),
            "busy": min(100, round(100 * os.getloadavg()[0] / (os.cpu_count() or 1)))}


async def projects() -> dict:
    """Projects of the first root by their name, those of the others as `<root>/<name>`."""
    first, *others = roots()
    names = list_projects(first)
    for root in others:
        names += [f"{root.name}/{n}" for n in list_projects(root) if root / n not in roots()]
    return {"root": " and ".join(map(str, roots())), "names": names}


async def folder(name: str = "") -> dict | None:
    """The folder of a project, or the home folder without a name. None: there is no such project (any more)."""
    where, _, leaf = name.rpartition("/")
    root = next((r for r in roots()[1:] if r.name == where), None) if where else roots()[0]
    try:
        path = resolve_project(root, leaf) if name and root else Path.home() if not name else None
    except ValueError:
        path = None
    if path is None:
        return None
    session = await sessions.find(path)
    return {"path": str(path), "running": bool(session and not session.dead)}


async def chats(path: str) -> list[dict]:
    return [asdict(c) for c in await asyncio.to_thread(list_chats, Path(path))]


async def open_chat(path: str, chat: str | None = None) -> dict:
    """Starts claude in `path`, or resumes `chat` there, and waits for its link. A running session of that folder is kept."""
    where = Path(path)
    before = await sessions.find(where)
    # tapping a folder = trusting it: the resumed TUI's trust dialog can't be answered from here, so pre-trust
    # (remote-control's own `Trust …? [y/N]` prompt is answered by wait_for_url)
    await asyncio.to_thread(sessions.trust, where)
    command = resume_cmd(chat, where.name) if chat else [*claude_cmd(), "--name", where.name]
    s = await sessions.start(where, sessions.in_login_shell(command), interactive=chat is not None)
    url = await sessions.wait_for_url(s.name, URL_WAIT, sessions.RC_URL_RE if chat else sessions.URL_RE)
    now = await sessions.find(where)
    return {"session": s.name, "url": url, "state": "stopped" if now is None else "exited" if now.dead else "running",
            "reused": bool(before and not before.dead), "tail": "" if url or now is None else await sessions.tail(s.name, 15)}


def mark(name: str) -> str:
    """A short mark of a project, chat or session name. A button carries it, and it is looked up again on the tap."""
    return hashlib.sha1(name.encode(errors="surrogateescape")).hexdigest()[:10]


def label(path: str) -> str:
    return "Home folder" if Path(path) == Path.home() else Path(path).name


async def find(key: str) -> dict | None:
    """The project with the mark `key` ("~": the home folder) and its live session. None: there is no such project (any more)."""
    name = "" if key == "~" else next((n for n in (await projects())["names"] if mark(n) == key), None)
    where = await folder(name) if name is not None else None
    if where is None:
        return None
    live = await sessions.find(Path(where["path"])) if where["running"] else None
    return {"path": where["path"], "label": label(where["path"]), "session": await about(live) if live else None}


async def about(s: sessions.Session) -> dict:
    """What the page of a session shows: since when, its link as far as the screen still has it, and its last lines."""
    _, meta = await sessions._tmux("display-message", "-p", "-t", f"={s.name}:", "#{session_created} #{@interactive}")
    since, interactive = (meta.split() + ["", ""])[:2]
    found = (sessions.RC_URL_RE if interactive == "1" else sessions.URL_RE).findall(await sessions.output(s.name))
    return {**asdict(s), "label": label(s.folder), "since": int(since) if since.isdigit() else 0,
            "url": found[-1].rstrip(".,)") if found and not s.dead else None, "tail": await sessions.tail(s.name)}


async def session(key: str) -> dict | None:
    """The session with the mark `key`, or None when it is gone."""
    found = next((s for s in await sessions.list_sessions() if mark(s.name) == key), None)
    return await about(found) if found else None


async def running() -> list[dict]:
    return [{**asdict(s), "label": label(s.folder)} for s in await sessions.list_sessions()]


async def tail(session: str, lines: int = 25) -> str:
    return await sessions.tail(session, lines)


async def stop(names: list[str]) -> None:
    """Stops those of `names` that are still there."""
    await asyncio.gather(*(sessions.stop(s.name) for s in await sessions.list_sessions() if s.name in names))


async def stop_older(before: int) -> int:
    """Stops the sessions that were started up to `before`: those of a Claude account that has been switched away from."""
    _, out = await sessions._tmux("list-sessions", "-F", "#{session_created} #{session_name}")
    old = {name for since, _, name in (line.partition(" ") for line in out.splitlines()) if since.isdigit() and int(since) <= before}
    names = [s.name for s in await sessions.list_sessions() if s.name in old]
    await stop(names)
    return len(names)


async def whoami() -> str:
    return account.current()


async def login(email: str) -> dict:
    url = await account.start(email)
    return {"url": url, "screen": "" if url else await account.screen(15)}


async def login_code(code: str, seen: str | None = None) -> dict:
    result = await account.submit(code, seen)
    return {"result": result, "screen": await account.screen(), "at": int(time.time()),
            "running": [s.name for s in await sessions.list_sessions() if not s.dead]}


async def github() -> str | None:
    return await gh.user()


async def github_login() -> dict:
    code = await gh.start()
    return {"code": code, "screen": "" if code else await gh.screen()}


async def github_result(code: str) -> dict:
    state = await gh.result(code)
    return {"state": state, "user": await gh.user() if state == "ok" else None, "screen": await gh.screen() if state == "failed" else ""}


async def targets() -> list[dict]:
    return await asyncio.to_thread(chatfiles.targets)


async def receive(file: dict, target: str) -> dict:
    return await asyncio.to_thread(chatfiles.receive, file, target)


async def send_files(paths: list[str], chat: int | None = None) -> dict:
    return await asyncio.to_thread(chatfiles.send_files, paths, chat)


async def keep_files(chat: int, question: dict) -> None:
    chatfiles.keep_files(chat, question)


async def kept_files(chat: int, question: str) -> dict | None:
    return chatfiles.kept_files(chat, question)


async def vpc(cmd: str, args: dict | None = None):
    """One request to the agent of Docketrun Assist on this PC. The bot's service has no XDG_RUNTIME_DIR."""
    folder = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    writer = None
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(f"{folder}/vpc/ctl.sock", limit=2**20), 5)
        writer.write(json.dumps({"cmd": cmd, "args": args or {}}).encode() + b"\n")
        answer = json.loads(await asyncio.wait_for(reader.readline(), APP_WAIT.get(cmd, 10)))
    except (OSError, ValueError, asyncio.TimeoutError):
        raise RuntimeError(f"Docketrun Assist is not running on {chatfiles.pc_name()}.") from None
    finally:
        if writer:
            writer.close()
    if "error" in answer:
        raise RuntimeError(answer["error"])
    return answer["ok"]


OPS = {f.__name__: f for f in (info, projects, folder, find, chats, open_chat, running, session, tail, stop, stop_older, sessions.clear, whoami,
                               login, login_code, github, github_login, github_result, targets, receive, send_files, keep_files, kept_files, vpc)}


def read_env(file: Path) -> None:
    """The service gets its settings from systemd, a call through ssh has none: those that matter here are read from the same .env."""
    for key, value in chatfiles.settings(file).items():
        if key in ("PROJECTS_ROOT", "CLAUDE_CMD", "GITHUB_SCOPES"):
            os.environ.setdefault(key, value)


def main() -> None:
    read_env(Path(__file__).with_name(".env"))
    try:
        request = json.load(sys.stdin)
        answer = {"ok": asyncio.run(OPS[request["op"]](**request["args"]))}
    except Exception as e:  # noqa: BLE001 - whatever it is, the other PC has to show it
        answer = {"error": str(e) or type(e).__name__}
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
