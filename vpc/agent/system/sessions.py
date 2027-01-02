"""The topics `sessions` and `users`: who is logged in, locked and since when idle; who has an account. logind answers
for the sessions; only GNOME knows how long the owner of the desktop has been idle."""
import json
import os

from ..context import VpcError

_PROPS = ["-p", "Id", "-p", "Name", "-p", "Type", "-p", "State", "-p", "Class", "-p", "Remote", "-p", "LockedHint"]
_IDLE = ["busctl", "--user", "--json=short", "call", "org.gnome.Mutter.IdleMonitor",
         "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor", "GetIdletime"]


async def _show(ctx, session: str) -> dict:
    rc, out, _ = await ctx.run(["loginctl", "show-session", session, *_PROPS], timeout=5)
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line) if rc == 0 else {}


async def display_session(ctx) -> tuple[str, dict] | None:
    """(id, properties) of the owner's desktop, None when he is not logged in at one."""
    rc, out, _ = await ctx.run(["loginctl", "show-user", str(os.getuid()), "-p", "Display", "--value"], timeout=5)
    session = out.strip()
    if rc != 0 or not session:
        return None
    found = await _show(ctx, session)
    if found.get("Type") not in ("wayland", "x11", "mir") or found.get("State") == "closing":
        return None
    return session, found


async def _idle(ctx) -> int | None:
    try:
        rc, out, _ = await ctx.run(_IDLE, env=await ctx.env(), timeout=5)
        return int(json.loads(out)["data"][0] // 1000) if rc == 0 else None
    except (VpcError, ValueError, KeyError, IndexError, TypeError):
        return None


async def rows(ctx) -> list[dict]:
    # the plain list: `--output=json` gives a table on systemd 259, and only the first column is needed
    rc, out, _ = await ctx.run(["loginctl", "list-sessions", "--no-legend"], timeout=5)
    if rc != 0:
        raise VpcError("failed", f"{ctx.pc} did not say who is logged in.")
    listed = [line.split()[0] for line in out.splitlines() if line.strip()]
    if not listed:
        return []
    mine = await display_session(ctx)
    rc, out, _ = await ctx.run(["loginctl", "show-session", *listed, *_PROPS], timeout=5)    # one program for all
    blocks = [dict(line.split("=", 1) for line in block.splitlines() if "=" in line) for block in out.split("\n\n")]
    if rc != 0:                                     # it stops at one that has just ended: each by itself then
        blocks = [await _show(ctx, session) for session in listed]
    found = []
    for props in blocks:
        # not the manager of a user or the greeter: nobody sits there. systemd 256 has more kinds (`user-early`: root)
        if not props.get("Class", "").startswith("user"):
            continue
        session = props.get("Id", "")
        found.append({"id": session, "user": props.get("Name", ""), "type": props.get("Type", ""),
                      "state": props.get("State", ""), "remote": props.get("Remote") == "yes",
                      "locked": props.get("LockedHint") == "yes",
                      "idle_s": await _idle(ctx) if mine and mine[0] == session else None})
    return found


async def read(ctx, args) -> dict:
    # who is logged in: `closing` has left. `power.impact` still counts it, because a restart ends what runs on.
    return {"rows": [row for row in await rows(ctx) if row["state"] != "closing"]}


async def users(ctx, args) -> dict:
    """Accounts of people (uid 1000 and up). `me` is the owner's own, whose password this app never changes."""
    rc, passwd, _ = await ctx.run(["getent", "passwd"], timeout=10)
    if rc != 0:
        raise VpcError("failed", "The list of users cannot be read.")
    _, group, _ = await ctx.run(["getent", "group", "sudo"], timeout=10)
    fields = group.strip().split(":")
    gid, members = (int(fields[2]), set(fields[3].split(","))) if len(fields) > 3 else (None, set())
    found = []
    for line in passwd.splitlines():
        parts = line.split(":")
        if len(parts) == 7 and 1000 <= int(parts[2]) < 60000:
            found.append({"name": parts[0], "uid": int(parts[2]), "full": parts[4].split(",")[0],
                          "admin": parts[0] in members or int(parts[3]) == gid, "shell": parts[6],
                          "me": int(parts[2]) == os.getuid()})
    return {"rows": sorted(found, key=lambda u: u["uid"])}
