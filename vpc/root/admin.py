"""The op `admin` (contracts 8, 27.6). From the agent only what looks or takes away; the rest from uid 0: `sudo vpc`
and the setup."""
import re
import time

from vpc.common.protocol import VpcError

from . import bottoken
from .areas.login import off_at_pc, set_at_pc
from .auth import invite, peers
from .botapi import BotApi


def _status(core) -> dict:
    held, off = core.login.data.get("hold") is not None, core.login.data.get("off")
    web = "held" if held else "set" if core.login.is_set else "off" if off else "none"
    return {"on": not core.store.state["off"], "pin_set": core.pins.is_set, "devices": len(core.devices.all),
            "browser_door": core.store.state["door"], "login": web == "set", "web": web, "clock": core.clock.synced(),
            **core.invites.pending()}


def _devices(core) -> dict:
    return {"rows": core.devices.rows(), "browser_door": core.store.state["door"]}


def _done(work):
    def run(core, **given) -> bool:
        work(core, **given)
        return True
    return run


def _logged(event: str, work):
    """Without an app there is no `act` line, so the event itself says it. What takes access away never waits for the
    log."""
    def run(core) -> bool:
        try:
            work(core)
        finally:
            core.audit.write(event)
        return True
    return run


def _close_door(core) -> None:
    try:
        core.web.close()
    finally:
        core.audit.write("act", {"act": "vpc.web.door", "args": {"open": False}})


def _not_me(core, device: str | None = None, round: int | None = None) -> dict:
    """`trust_ended` is there when this PC takes no pass of another any more: its browsers then do not come back by a
    new password, this PC has to take part in the login again (25.5)."""
    had = bool(core.login.data.get("trusts"))
    done = core.login.not_me(device, round)
    ended = had and not core.login.data.get("trusts")
    return {"done": done, **({"trust_ended": True} if ended else {})}


def _pair(core) -> dict:
    core.trust_clock()
    return core.pairing.new_code()


async def _pin(core, new_pin: str) -> bool:
    core.trust_clock()
    await core.pins.set(new_pin)
    try:
        core.lock_all()
    finally:                                    # the PIN is new by now, so the log has to say so
        core.audit.write("lock_all", {"why": "sudo vpc pin"})
    return True


def _on(core) -> None:
    core.trust_clock()
    core.on()


def _log(core, verify: bool = False) -> dict:
    return core.audit.verify() if verify else core.audit.rows(None, 200)


async def _setup(core, on: bool, code: str | None = None) -> bool:
    """A setup of this PC runs (27.6). `code`: the hash that /opt/vpc will have, so that this one change is silent."""
    if not on:
        return True
    if code is not None and not re.fullmatch(r"[0-9a-f]{64}", code):
        raise VpcError("bad_args", "code: not a hash.")
    await core.changes.look()                   # also a restart that somebody planned at the PC
    if planned := next((one for one in core.changes.all() if one["kind"] == "count"), None):
        at = time.strftime("%H:%M", time.localtime(core.clock.wall() + planned["seconds_left"]))
        raise VpcError("refused", f"A restart is planned at {at}. Cancel it first.")
    if any(job["state"] == "running" and job["kind"].startswith("pkg.") for job in core.jobs.each()):
        raise VpcError("refused", "Packages are being changed. Wait until that has ended.")
    if code:
        with core.store.edit("state") as new:
            new["announced"] = code
    return True


def _reload(core) -> bool:
    """root.json and bot.env again: the setup has changed the name, the sharing, the address or the server."""
    try:
        core.config.reload()
    except (OSError, ValueError, KeyError, TypeError):
        raise VpcError("failed", "The settings cannot be read. Nothing was changed.") from None
    core.notices.api = BotApi(core.config)
    core.key.host, core.audit.pc = core.config.host, core.config.pc
    core.invites.look_moved()
    core.peers.write()
    for host in core.invites.to_call():
        core.emit({"event": "join", "host": host})
    return True


ADMIN = {
    "status": (_status, {}), "devices": (_devices, {}),
    "remove": (_done(lambda core, device: core.devices.remove(device, "removed at the PC or in the chat")),
               {"device": "str(16)"}),
    "remove_browsers": (_done(lambda core: core.devices.remove_browsers()), {}),
    "lock_all": (_logged("lock_all", lambda core: core.lock_all()), {}),
    "off": (_logged("off", lambda core: core.off()), {}),
    "deny_web": (lambda core, req: {"login_shut": core.web.deny(req)}, {"req": "str(32)"}),
    "close_door": (_done(_close_door), {}),
    "login_off": (_done(off_at_pc), {}),
    "not_me": (_not_me, {"device": "str(16)?", "round": "int?"}),
    **peers.ADMIN, **invite.ADMIN, **bottoken.ADMIN,
}
ROOT = {"pair": (_pair, {}), "pin": (_pin, {"new_pin": "str(200)"}), "on": (_done(_on), {}),
        "login_set": (set_at_pc, {"user": "str(200)", "password": "str(600)"}), "log": (_log, {"verify": "bool?"}),
        "setup": (_setup, {"on": "bool", "code": "str(64)?"}), "reload": (_reload, {}),
        **peers.ROOT, **invite.ROOT, **bottoken.ROOT}
