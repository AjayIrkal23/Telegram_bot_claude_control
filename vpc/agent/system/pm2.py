"""The topic `pm2` and the action `pm2.op`. The command would start a daemon of its own where none runs, so it is only
called while the daemon of the pid file lives, with that daemon's PATH and PM2_HOME. `pm2 jlist` prints every
environment variable of every program: only the fields of the topic leave this module."""
import json
import re
from pathlib import Path

from ...common import mask
from ..context import VpcError
from . import sysfs

PIDFILE = str(Path.home() / ".pm2" / "pm2.pid")


def daemon_env() -> dict | None:
    """What the command needs to reach the running daemon, or None when none runs."""
    pid = sysfs.number(PIDFILE)
    if not pid or not sysfs.text(sysfs.proc(pid, "cmdline"), "").startswith("PM2 "):
        return None
    try:
        with open(sysfs.proc(pid, "environ"), "rb") as file:
            pairs = [item.decode("utf-8", "replace").partition("=") for item in file.read().split(b"\0")]
    except OSError:
        return None
    found = {name: value for name, _, value in pairs if name in ("PATH", "PM2_HOME", "HOME")}
    home = found.get("HOME", str(Path.home()))
    return {"PATH": found.get("PATH", "/usr/bin:/bin"), "PM2_HOME": found.get("PM2_HOME", f"{home}/.pm2"), "HOME": home}


async def _list(ctx) -> tuple[list[dict], dict]:
    env = daemon_env()
    if env is None:
        raise VpcError("not_supported", f"pm2 does not run on {ctx.pc}.")
    rc, out, _ = await ctx.run(["pm2", "jlist"], env=env, timeout=20)
    listed = re.search(r"^\[[{\]].*", out, re.M | re.S)           # pm2 may say something of its own before the list
    try:
        found = json.loads(listed[0] if rc == 0 and listed else "")
    except ValueError:
        raise VpcError("failed", "pm2 did not answer.") from None
    return found, env


async def read(ctx, args) -> dict:
    found, _ = await _list(ctx)
    return {"rows": [{"id": p["pm_id"], "name": p["name"], "status": p.get("pm2_env", {}).get("status", ""),
                      "restarts": p.get("pm2_env", {}).get("restart_time", 0), "cpu": p.get("monit", {}).get("cpu"),
                      "mem": p.get("monit", {}).get("memory")} for p in found]}


async def op(ctx, args: dict) -> None:
    found, env = await _list(ctx)
    program = next((p for p in found if p["pm_id"] == args["id"] and p["name"] == args["name"]), None)
    if program is None:
        raise VpcError("not_found", f"pm2 has no program {args['name'][:60]} under that number any more.")
    if args["op"] == "start" and program.get("pm2_env", {}).get("status") in ("online", "launching"):
        return                      # somebody else was faster: `pm2 start` would restart it under his work
    rc, out, err = await ctx.run(["pm2", args["op"], str(args["id"])], env=env, timeout=90)
    if rc:
        lines = (err or out).strip().splitlines()
        raise VpcError("failed", mask.command(lines[-1])[:200] if lines else f"pm2 ended with {rc}.")
