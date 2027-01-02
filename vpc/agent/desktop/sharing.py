"""Desktop and media sharing (`sys.sharing`, which asks for the PIN): grdctl and the user's units."""
import re

from ..context import VpcError
from . import probe


async def _run(ctx, argv: list[str], env: dict) -> None:
    rc, _, err = await ctx.run(argv, env=env, timeout=30)
    if rc != 0:
        line = err.strip().splitlines()[-1][:200] if err.strip() else f"{argv[0]} did not do it."
        raise VpcError("failed", line)


async def _without_password(ctx, env: dict) -> bool:
    """Whether RDP surely has no user name or no password: GNOME then switches it on all the same and lets nobody in.
    What cannot be read is no reason to refuse. grdctl hides what is set, and it is never asked to show it."""
    out = await probe.output(ctx, ["grdctl", "status"], env | {"LC_ALL": "C.UTF-8"}) or ""
    rdp = re.search(r"^RDP:\n((?:[ \t].*\n?)*)", out, re.M)
    return bool(rdp and re.search(r"(Username|Password): \(empty\)", rdp[1]))


async def sharing(ctx, args: dict) -> None:
    service, on = args["service"], args["on"]
    env = await ctx.env()
    if service == "vnc" and env.get("XDG_SESSION_TYPE") != "x11":
        raise VpcError("not_supported", f"{ctx.pc} shares its desktop with RDP only.")
    if service == "rygel":
        await _run(ctx, ["systemctl", "--user", "enable" if on else "disable", "--now", "rygel.service"], env)
        return
    if service == "rdp" and on and await _without_password(ctx, env):
        raise VpcError("not_supported", f"It has no password yet, so nobody could connect. Switch it on once in the "
                                        f"Settings of {ctx.pc}, on its live screen: that makes one.")
    await _run(ctx, ["grdctl", service, "enable" if on else "disable"], env)
    if on:
        await _run(ctx, ["systemctl", "--user", "enable", "--now", "gnome-remote-desktop.service"], env)
