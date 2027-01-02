"""The power actions of the agent: lock, unlock, log out, screens off and on, power mode. Restart and power off are
vpc-root's. `power.lock` also runs without a browser: the core calls it after an unlock that changed something."""
from ...common import mask
from ..context import VpcError
from . import sessions

_MUTTER = ["busctl", "--user", "set-property", "org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
           "org.gnome.Mutter.DisplayConfig", "PowerSaveMode", "i"]
_PROFILES = ["busctl", "set-property", "net.hadess.PowerProfiles", "/net/hadess/PowerProfiles",
             "net.hadess.PowerProfiles", "ActiveProfile", "s"]


async def _done(ctx, argv: list[str], env: dict | None = None) -> None:
    rc, _, err = await ctx.run(argv, env=env, timeout=20)
    if rc != 0:
        lines = err.strip().splitlines()
        raise VpcError("failed", mask.command(lines[-1])[:200] if lines else f"{argv[0]} ended with {rc}.")


_NOBODY = "Nobody is logged in at the desktop of {}."
_NOT_THERE = "was not provided by any"                      # D-Bus of a program that does not run and cannot be started


async def _desktop(ctx) -> tuple[str, dict]:
    found = await sessions.display_session(ctx)
    if not found:
        raise VpcError("not_supported", _NOBODY.format(ctx.pc))
    return found


async def lock(ctx, args: dict) -> None:
    session, _ = await _desktop(ctx)
    await _done(ctx, ["loginctl", "lock-session", session])


async def unlock(ctx, args: dict) -> dict:
    """`changed` says whether there was a lock: only then does the core lock again when he leaves."""
    session, props = await _desktop(ctx)
    if props.get("LockedHint") != "yes":
        return {"changed": False}
    await _done(ctx, ["loginctl", "unlock-session", session])
    return {"changed": True}


async def logout(ctx, args: dict) -> None:
    session, _ = await _desktop(ctx)
    await _done(ctx, ["loginctl", "terminate-session", session])


async def _screens(ctx, mode: str) -> None:
    try:
        await _done(ctx, [*_MUTTER, mode], await ctx.env())
    except VpcError as error:
        if _NOT_THERE in error.msg:
            raise VpcError("not_supported", _NOBODY.format(ctx.pc)) from None
        raise


async def screen_off(ctx, args: dict) -> None:
    await _screens(ctx, "3")


async def screen_on(ctx, args: dict) -> None:
    await _screens(ctx, "0")


async def profile(ctx, args: dict) -> None:
    try:
        await _done(ctx, [*_PROFILES, args["name"]])
    except VpcError as error:
        if _NOT_THERE in error.msg:                         # no power-profiles-daemon on this PC
            raise VpcError("not_supported", f"{ctx.pc} has no power modes.") from None
        raise
