"""Desktop and media sharing (`sys.sharing`, which asks for the PIN): grdctl and the user's units."""
from ..context import VpcError


async def _run(ctx, argv: list[str], env: dict) -> None:
    rc, _, err = await ctx.run(argv, env=env, timeout=30)
    if rc != 0:
        line = err.strip().splitlines()[-1][:200] if err.strip() else f"{argv[0]} did not do it."
        raise VpcError("failed", line)


async def sharing(ctx, args: dict) -> None:
    service, on = args["service"], args["on"]
    env = await ctx.env()
    if service == "vnc" and env.get("XDG_SESSION_TYPE") != "x11":
        raise VpcError("not_supported", f"{ctx.pc} shares its desktop with RDP only.")
    if service == "rygel":
        await _run(ctx, ["systemctl", "--user", "enable" if on else "disable", "--now", "rygel.service"], env)
        return
    await _run(ctx, ["grdctl", service, "enable" if on else "disable"], env)
    if on:
        await _run(ctx, ["systemctl", "--user", "enable", "--now", "gnome-remote-desktop.service"], env)
