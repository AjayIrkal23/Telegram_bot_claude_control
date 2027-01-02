"""The open windows: on Wayland through our GNOME extension (Mutter lets nobody else list them), on X11 through Wnck.
Which of the two is decided by what is on the bus and by the kind of session, never by the PC."""
import json

from ..context import VpcError
from ..system import signals
from . import gs

EXTENSION = ("in.docketrun.Pc1", "/in/docketrun/Pc1", "in.docketrun.Pc1")
_CALL = ["busctl", "--user", "--json=short", "call"]
AFTER_LOGOUT = "This comes after the next log-out at {pc}."
NOBODY = "Nobody is logged in at {pc}."
IGNORED = "{pc} did not do it. Its screen may be locked, or the Activities overview is open there."


def _session(env: dict) -> str:
    return env.get("XDG_SESSION_TYPE") or ("wayland" if env.get("WAYLAND_DISPLAY") else "x11" if env.get("DISPLAY")
                                           else "")


async def has_extension(ctx, env: dict) -> bool:
    try:
        rc, out, _ = await ctx.run([*_CALL, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                    "NameHasOwner", "s", EXTENSION[0]], env=env, timeout=5)
        return rc == 0 and json.loads(out)["data"][0] is True
    except (VpcError, ValueError, KeyError, IndexError):
        return False


async def backend(ctx, env: dict) -> str:
    """`extension` or `x11`; raises not_supported with the reason when there is neither."""
    if await has_extension(ctx, env):
        return "extension"
    if _session(env) == "x11" and env.get("DISPLAY"):
        return "x11"
    reason = AFTER_LOGOUT if _session(env) == "wayland" else NOBODY
    raise VpcError("not_supported", reason.format(pc=ctx.pc))


async def ask_extension(ctx, env: dict, method: str, arg=None):
    return (await gs.helper(ctx, "extension.py", {"method": method, "arg": arg}, env))["value"]


async def listed(ctx, env: dict) -> list[dict]:
    if await backend(ctx, env) == "extension":
        return json.loads(await ask_extension(ctx, env, "Windows"))
    return await gs.helper(ctx, "wnck.py", {"op": "list"}, env)


async def app_ids(ctx, env: dict) -> set[str]:
    """The desktop ids of the programs with a window, for the mark `running`; none when the windows cannot be listed."""
    try:
        found = await listed(ctx, env)
    except (VpcError, ValueError):
        return set()
    ids = {str(one.get("app") or "").lower() for one in found}
    return ids | {f"{one}.desktop" for one in ids if not one.endswith(".desktop")}


async def topic(ctx, args: dict) -> dict:
    env = await ctx.env()
    try:
        return {"rows": await listed(ctx, env)}
    except VpcError as error:
        if error.code != "not_supported":
            raise
        return {"rows": [], "reason": error.msg}


async def _find(ctx, env: dict, number: int) -> dict:
    found = next((one for one in await listed(ctx, env) if one["id"] == number), None)
    if found is None:
        raise VpcError("not_found", "That window is closed already.")
    return found


async def _act(ctx, what: str, method: str, number: int) -> None:
    env = await ctx.env()
    await _find(ctx, env, number)
    if await backend(ctx, env) == "extension":
        try:
            await ask_extension(ctx, env, method, number)
        except VpcError:
            await _find(ctx, env, number)       # it may have closed in between, which has words of its own
            raise
        return
    done = await gs.helper(ctx, "wnck.py", {"op": what, "id": number}, env)
    if done is None:
        raise VpcError("not_found", "That window is closed already.")
    if not done:
        raise VpcError("failed", IGNORED.format(pc=ctx.pc))


async def activate(ctx, args: dict) -> None:
    await _act(ctx, "activate", "Activate", args["id"])


async def minimize(ctx, args: dict) -> None:
    await _act(ctx, "minimize", "Minimize", args["id"])


async def close(ctx, args: dict) -> None:
    await _act(ctx, "close", "Close", args["id"])


async def force_quit(ctx, args: dict) -> None:
    """Ends the window's process. A protected one answers `need_danger`, as `proc.signal` does."""
    window = await _find(ctx, await ctx.env(), args["id"])
    pid = window.get("pid") or 0
    try:
        start = signals.started(pid) if pid > 0 else None
    except (OSError, ValueError, IndexError):
        start = None
    if start is None:
        raise VpcError("not_supported", "This window does not say which program it is.")
    await signals.signal_(ctx, {"pid": pid, "start": start, "sig": "kill"})
