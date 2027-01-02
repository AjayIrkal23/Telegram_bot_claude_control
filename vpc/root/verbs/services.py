"""svc.system and svc.protected: one unit, one of seven words for systemctl (contracts 10.2 and 10.3).

A stop reaches further than its unit: under other names, to what stops along, and a start ends what conflicts with it.
All of that is asked of systemd each time, so that no way round leads to something protected."""
import re

from vpc.common import protect
from vpc.common.protocol import VpcError

from .common import may, out, strictest

# no targets, slices, scopes, mounts: `start poweroff.target` would switch the PC off. No pattern either
UNIT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9:_.\\@-]{0,190}\.(?:service|socket|timer|path)")
SHOW = ["systemctl", "show", "-p",
        "Id,Names,LoadState,Requires,Wants,BindsTo,Conflicts,ConflictedBy,Before,SuccessAction", "--"]
STOPPED = ["systemctl", "show", "-p", "Id,RequiredBy,RequisiteOf,BoundBy,ConsistsOf,PropagatesStopTo", "--"]
_DOWN = {f"{name}.target" for name in (
    "shutdown", "final", "umount", "poweroff", "reboot", "soft-reboot", "kexec", "halt", "exit", "rescue", "emergency",
    "sleep", "suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate")}
# the services that do it: what has to run before one of them is a step of it, such as nvidia-suspend
_ACTS = {f"systemd-{name}.service" for name in (
    "poweroff", "reboot", "soft-reboot", "kexec", "halt", "suspend", "hibernate", "hybrid-sleep",
    "suspend-then-hibernate")}


async def _facts(rctx, unit: str) -> dict[str, list[str]]:
    text = await out(rctx, [*SHOW, unit])
    facts = {key: value.split() for key, _, value in (line.partition("=") for line in text.splitlines())}
    if facts.get("LoadState", ["not-found"]) == ["not-found"]:
        raise VpcError("not_found", f"{rctx.config.pc} has no {unit}.")
    return facts


async def _along(rctx, unit: str, main: str) -> set[str] | None:
    """What stops with it, None when nobody knows. The unit by name too: '*' only finds what systemd has loaded."""
    rc, text, _ = await rctx.run([*STOPPED, unit, "*"])
    return protect.stop_map(text).get(main) if rc == 0 else None


async def _verdict(rctx, unit: str, op: str) -> tuple[str, str] | None:
    pc, facts = rctx.config.pc, await _facts(rctx, unit)
    names = {unit, *facts.get("Id", []), *facts.get("Names", [])}
    ends = op in ("stop", "restart", "disable", "mask")
    along = await _along(rctx, unit, facts.get("Id", [unit])[0]) if ends else ()
    found = [protect.check("unit", name, op, pc, also=along) for name in names]
    if any(name.startswith("vpc-undo-") for name in names):
        found.append(("refuse", "That is the way back of a change. Keep the change, or take it back."))
    if op in ("start", "restart"):
        pulls = {*facts.get("Requires", []), *facts.get("Wants", []), *facts.get("BindsTo", [])}
        acts = pulls & _DOWN or _ACTS & set(facts.get("Before", []))
        if acts or facts.get("SuccessAction", ["none"]) != ["none"]:
            found.append(("refuse", f"That would switch {pc} off or let it sleep. Use the page Power."))
        found += [protect.check("unit", other, "stop", pc)
                  for other in {*facts.get("Conflicts", []), *facts.get("ConflictedBy", [])} if UNIT.fullmatch(other)]
    return strictest(found)


async def change(rctx, args: dict, secret: dict) -> None:
    unit, op = args["unit"], args["op"]
    if not UNIT.fullmatch(unit):
        raise VpcError("bad_args", "The whole name of a service, socket, timer or path.")
    may(rctx, await _verdict(rctx, unit, op), "svc.protected", args)
    try:
        await out(rctx, ["systemctl", op, "--", unit], line=0)
    except VpcError as error:
        if error.code == "timeout":                 # only our systemctl was ended; systemd goes on with it
            error = VpcError("timeout", f"{unit} takes longer than a minute. It goes on; look at it again soon.")
        raise error from None
