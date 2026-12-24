"""The programs of the desktop (ui-settings.md 3): the list, their icons, starting them, start at login and defaults."""
import asyncio
import os
import re
from pathlib import Path

from .. import env as programs
from ..context import VpcError
from . import gs, windows
from .rows_system import MIME

_MIME = re.compile(r"[\w.+-]{1,60}/[\w.+-]{1,60}")
_SCOPE = ["systemd-run", "--user", "--scope", "--collect", "--quiet", "--slice=app.slice", "--"]
_TOGGLES = ("Hidden=", "X-GNOME-Autostart-enabled=")


async def listed(ctx, env: dict | None = None) -> list[dict]:
    return await gs.helper(ctx, "apps.py", {"op": "list"}, env)


async def _app(ctx, app_id: str, env: dict) -> dict:
    found = next((one for one in await listed(ctx, env) if one["id"] == app_id), None)
    if found is None:
        raise VpcError("not_found", "This app is not installed.")
    return found


# ---- start at login

def _config(env: dict) -> Path:
    return Path(env.get("XDG_CONFIG_HOME") or Path(env.get("HOME") or os.path.expanduser("~"), ".config"))


def _system_entry(env: dict, app_id: str) -> Path | None:
    for folder in (env.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":"):
        path = Path(folder, "autostart", app_id)
        if path.is_file():
            return path
    return None


def _is_on(path: Path) -> bool:
    lines = {line.strip().lower() for line in path.read_text("utf-8", "replace").splitlines()}
    return "hidden=true" not in lines and "x-gnome-autostart-enabled=false" not in lines


def autostarts(env: dict, app_id: str) -> bool:
    user = _config(env) / "autostart" / app_id
    found = user if user.is_file() else _system_entry(env, app_id)
    return bool(found) and _is_on(found)


def _switched(text: str, on: bool) -> str:
    """The entry with its `Hidden` set, everything else as it was."""
    lines = [line for line in text.splitlines() if not line.startswith(_TOGGLES)]
    if not on:
        at = next((n for n, line in enumerate(lines) if line.strip() == "[Desktop Entry]"), -1)
        lines.insert(at + 1, "Hidden=true")
    return "\n".join(lines) + "\n"


def _write_autostart(env: dict, app: dict, on: bool) -> None:
    folder = _config(env) / "autostart"
    user = folder / app["id"]
    if on and not user.is_file() and _system_entry(env, app["id"]):
        return                                  # it starts already, and no file of ours is needed
    source = user if user.is_file() else _system_entry(env, app["id"]) or Path(app["file"])
    text = _switched(source.read_text("utf-8", "replace"), on)
    folder.mkdir(parents=True, exist_ok=True)
    beside = user.with_name(f".{user.name}.new")
    beside.write_text(text, "utf-8")
    os.replace(beside, user)


# ---- handlers

async def topic(ctx, args: dict) -> dict:
    env = await ctx.env()
    found, running = await asyncio.gather(listed(ctx, env), windows.app_ids(ctx, env))
    return {"rows": [{"id": one["id"], "name": one["name"], "running": one["id"].lower() in running,
                      "autostart": autostarts(env, one["id"])} for one in found]}


async def icons(ctx, args: dict) -> dict:
    return await gs.helper(ctx, "apps.py", {"op": "icons", "ids": args["ids"]})


async def _start(ctx, argv: list[str], env: dict) -> None:
    """In a scope of its own, so that it lives on; nothing of it is read, or the call would wait for the app to end."""
    proc = await programs.start([*_SCOPE, *argv], env, stdin=asyncio.subprocess.DEVNULL,
                                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    try:
        if await asyncio.wait_for(proc.wait(), 15) != 0:
            raise VpcError("failed", f"{ctx.pc} could not start it.")
    except asyncio.TimeoutError:
        pass                                    # it runs on; gio waits for some programs


async def launch(ctx, args: dict) -> None:
    env = await ctx.env()
    app = await _app(ctx, args["id"], env)
    await _start(ctx, ["gio", "launch", app["file"], *args.get("paths", [])], env)


async def open_(ctx, args: dict) -> None:
    target = args["target"]
    if not re.match(r"https?://[^\s]+$", target) and not (target.startswith("/") and os.path.exists(target)):
        raise VpcError("bad_args", "A web address that starts with http, or a file of this PC.")
    await _start(ctx, ["gio", "open", target], await ctx.env())


async def autostart(ctx, args: dict) -> None:
    env = await ctx.env()
    app = await _app(ctx, args["id"], env)
    try:
        await programs.in_thread(_write_autostart, env, app, args["on"])
    except OSError:
        raise VpcError("failed", "The autostart file cannot be written.") from None


async def default(ctx, args: dict) -> None:
    kind = args["type"]
    mimes = MIME.get(kind) or ([kind] if _MIME.fullmatch(kind) else None)
    if not mimes:
        raise VpcError("bad_args", "That is no kind of file.")
    env = await ctx.env()
    await _app(ctx, args["id"], env)
    for mime in mimes:
        rc, _, err = await ctx.run(["gio", "mime", mime, args["id"]], env=env, timeout=10)
        if rc != 0:
            raise VpcError("failed", err.strip()[:200] or "The default could not be set.")
