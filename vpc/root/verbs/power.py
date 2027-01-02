"""power.reboot, power.off, power.cancel (contracts 11, `count`): ten seconds are counted here, a longer delay is
logind's own plan, which also holds when vpc-root is gone."""
import json

from vpc.common.protocol import VpcError

from .common import out

INHIBITORS = ["busctl", "--json=short", "call", "org.freedesktop.login1", "/org/freedesktop/login1",
              "org.freedesktop.login1.Manager", "ListInhibitors"]
_KINDS = {"power.reboot": ("Restart", "reboot", "-r"), "power.off": ("Power off", "poweroff", "-h")}


async def _nobody_at_work(rctx) -> None:
    """apt and fwupd hold logind's lock while they write. What a program of a user holds does not stop him: he has
    confirmed, and could not close it from afar."""
    try:
        rows = json.loads((await rctx.run(INHIBITORS, timeout=10))[1])["data"][0]
        at_work = [str(who) for what, who, _, mode, uid, _ in rows
                   if "shutdown" in what.split(":") and mode == "block" and uid == 0]
    except (VpcError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return                                  # logind does not say, or hangs: no reason to keep him from restarting
    if at_work:
        raise VpcError("busy", f"{at_work[0][:60]} is at work and must not be cut off. Try again when it is done.")


async def down(rctx, args: dict, secret: dict) -> dict:
    what, verb, flag = _KINDS[rctx.act]
    minutes = args["delay_min"]
    await rctx.core.changes.look()              # a plan that somebody made at the PC: then this one is busy

    async def now() -> None:
        await _nobody_at_work(rctx)
        await out(rctx, ["systemctl", verb, "--check-inhibitors=no"])

    async def plan() -> None:
        await _nobody_at_work(rctx)
        if minutes:
            await out(rctx, ["shutdown", flag, f"+{minutes}"])
    later = {"undo": {"run": [["shutdown", "-c"]]}} if minutes else {"apply": now}
    return {"change": await rctx.guard("count", what, minutes * 60 or 10, prepare=plan, **later)}


async def cancel(rctx, args: dict, secret: dict) -> None:
    if not await rctx.cancel_count():
        raise VpcError("not_found", "No restart is planned.")
