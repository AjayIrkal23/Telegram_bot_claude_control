"""The topics `services` and `timers` and the action `svc.user`. systemd answers: the list at every look, the unit files
every 30 s and as soon as one was changed (up to 2 s on girni), what stops along with what (and where its memory is
counted) once a minute, because that costs 140 ms. System units are changed by vpc-root (`svc.system`), which asks the
same questions again."""
import asyncio
import json
import os
import re
import time
from functools import lru_cache
from pathlib import Path

from ...common import mask, protect
from ...common.protect_rules import SESSION
from ..context import VpcError
from . import sysfs

# no targets, slices, scopes, mounts: `start poweroff.target` would switch the PC off. No pattern either
UNIT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9:_.\\@-]{0,190}\.(?:service|socket|timer|path)")
OPS = ("start", "stop", "restart", "enable", "disable", "mask")
_STOPS = "Id,RequiredBy,RequisiteOf,BoundBy,ConsistsOf,PropagatesStopTo"
_PULLS = ("Requires", "Wants", "BindsTo")
# services that do what a target of UNIT is refused for (systemd-poweroff.service, the user's systemd-exit.service)
_DOWN = {f"{name}.target" for name in (
    "shutdown", "final", "umount", "poweroff", "reboot", "soft-reboot", "kexec", "halt", "exit", "rescue", "emergency",
    "sleep", "suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate")}
_OFF = "That would switch {pc} off or let it sleep. Use the page Power."
# what stands before one of these is a step of it and pulls in no target: `nvidia-suspend` freezes the graphics cards
_ACTS = {f"systemd-{name}.service" for name in (
    "poweroff", "reboot", "soft-reboot", "kexec", "halt", "suspend", "hibernate", "hybrid-sleep",
    "suspend-then-hibernate")}
_BY_ITSELF = "systemd starts and stops this one only by itself."
_STATES = ("active", "inactive", "failed")
# where enable, disable, mask and an installation leave a link or a file
FOLDERS = {"system": ("/etc/systemd/system", "/run/systemd/system", "/usr/lib/systemd/system"),
           "user": (str(Path.home() / ".config/systemd/user"), f"/run/user/{os.getuid()}/systemd/user",
                    "/etc/systemd/user", "/usr/lib/systemd/user")}
_FACTS_FOR, _FILES_FOR = 60, 30
_ORDER = {"failed": 0, "active": 1, "activating": 1, "reloading": 1}
_kept: dict[tuple, tuple[float, object, object]] = {}          # key -> (when, what it was read from, value)


def forget() -> None:
    """For tests: everything that is kept between looks."""
    _kept.clear()


async def _systemctl(ctx, scope: str, *words, timeout: float = 20) -> tuple[int, str, str]:
    user = scope == "user"
    argv = ["systemctl", *(["--user"] if user else []), *words]
    return await ctx.run(argv, timeout=timeout, env=await ctx.env() if user else None)


async def _json(ctx, scope: str, *words) -> list:
    rc, out, err = await _systemctl(ctx, scope, *words)
    try:
        return json.loads(out) if rc == 0 else _fail(err)
    except ValueError:
        return _fail(err)


def _fail(err: str):
    lines = err.strip().splitlines()
    raise VpcError("failed", mask.command(lines[-1])[:200] if lines else "systemd did not answer.")


async def _keep(key: tuple, seconds: float, make, source=None):
    held = _kept.get(key)
    if held and held[1] == source and time.monotonic() - held[0] < seconds:
        return held[2]
    value = await make()
    _kept[key] = (time.monotonic(), source, value)
    return value


def _changed(scope: str) -> list[int]:
    """Moves as soon as a unit file is enabled, disabled, masked or installed: the times of those folders."""
    folders = []
    for base in FOLDERS[scope]:
        folders += [base, *(f"{base}/{name}" for name in sysfs.listing(base) if name.endswith((".wants", ".requires")))]
    found = []
    for folder in folders:
        try:
            found.append(os.stat(folder).st_mtime_ns)
        except OSError:
            found.append(0)
    return found


async def _files(ctx, scope: str, kind: str = "service") -> dict[str, str]:
    async def ask():
        return {f["unit_file"]: f["state"]
                for f in await _json(ctx, scope, "list-unit-files", f"--type={kind}", "--output=json")}
    return await _keep(("files", scope, kind), _FILES_FOR, ask, await asyncio.to_thread(_changed, scope))


def _props(text: str) -> dict[str, str]:
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def _ends_all(props: dict, scope: str) -> str:
    """Why this unit may not be started: it takes the PC down, or the user's systemd with the desktop in it."""
    pulled = {name for key in _PULLS for name in props.get(key, "").split()}
    if pulled & _DOWN or _ACTS & set(props.get("Before", "").split()) or props.get("SuccessAction", "none") != "none":
        return SESSION if scope == "user" else _OFF
    return ""


def _systemds_own(props: dict) -> set[str]:
    """What systemd refuses for this unit whoever asks: a button for it would do nothing."""
    words = {"RefuseManualStart": ("start", "restart"), "RefuseManualStop": ("stop", "restart")}
    return {op for word, ops in words.items() if props.get(word) == "yes" for op in ops}


async def _facts(ctx, scope: str, names: list[str]) -> dict[str, dict]:
    """unit -> {desc, cgroup, along: the services that end with it, down: why it may not be started, own: what systemd
    keeps to itself}."""
    async def ask():
        asked = (f"{_STOPS},Description,ControlGroup,SuccessAction,Before,RefuseManualStart,RefuseManualStop,"
                 f"{','.join(_PULLS)}")
        rc, out, _ = await _systemctl(ctx, scope, "show", "-p", asked, "--", *names)
        along = protect.stop_map(out) if rc == 0 else {}
        found = {}
        for block in out.split("\n\n") if rc == 0 else []:
            props = _props(block)
            if "Id" in props:
                found[props["Id"]] = {"desc": props.get("Description", ""), "cgroup": props.get("ControlGroup", ""),
                                      "along": frozenset(along.get(props["Id"], ())),
                                      "down": _ends_all(props, scope), "own": _systemds_own(props)}
        return found
    return await _keep(("facts", scope), _FACTS_FOR, ask)


@lru_cache(4096)
def _verdicts(kind: str, unit: str, pc: str, along: frozenset | None) -> dict:
    found = ((op, protect.check(kind, unit, op, pc, also=along)) for op in OPS)
    return {op: list(verdict) for op, verdict in found if verdict}


def _memory(cgroup: str) -> int | None:
    return sysfs.number(sysfs.under_sys("fs/cgroup", cgroup.lstrip("/"), "memory.current")) if cgroup else None


def _enabled(unit: str, files: dict) -> str:
    """An instance stands by its template."""
    return files.get(unit) or files.get(re.sub(r"@[^.]*\.", "@.", unit)) or ""


def _args(args: dict) -> tuple[str, str, str | None]:
    scope, q, state = args.get("scope"), args.get("q", ""), args.get("state")
    if scope not in ("system", "user") or not isinstance(q, str) or len(q) > 100 or state not in (None, *_STATES):
        raise VpcError("bad_args", "scope is system or user; q a short text; state active, inactive or failed.")
    return scope, q, state


def fits(row: dict, q: str, state: str | None) -> bool:
    """The page narrows its last list by the same rule while this one reads: web/src/areas/system/fits.ts."""
    done = state == "active" and row.get("sub") == "exited"       # the filter is "Running"; this one's row says "done"
    found = any(q.lower() in row[field].lower() for field in ("unit", "desc"))
    return (not state or row["active"] == state and not done) and found


def _rows(names: list[str], loaded: dict, files: dict, facts: dict, kind: str, pc: str) -> list[dict]:
    rows = []
    for unit in names:
        fact = facts.get(unit) or {"desc": "", "cgroup": "", "along": None, "down": "", "own": ()}
        # systemd says of a unit that it has not loaded only its name again
        one = loaded.get(unit) or {"active": "inactive", "sub": "dead",
                                   "description": "" if fact["desc"] == unit else fact["desc"]}
        row = {"unit": unit, "desc": one["description"], "active": one["active"], "sub": one["sub"],
               "enabled": _enabled(unit, files), "mem": _memory(fact["cgroup"])}
        verdicts = _verdicts(kind, unit, pc, fact["along"])
        # a refusal of the table says more than systemd's; a mere warning does not stand against it
        verdicts = verdicts | {op: ["refuse", _BY_ITSELF] for op in fact["own"]
                               if verdicts.get(op, [""])[0] != "refuse"}
        if fact["down"]:
            verdicts = verdicts | {op: ["refuse", fact["down"].replace("{pc}", pc)] for op in ("start", "restart")}
        if verdicts:
            row["protect"] = verdicts
        rows.append(row)
    return rows


async def read(ctx, args) -> dict:
    scope, q, state = _args(args)
    if args.get("count") and state == "failed":         # what the overview asks: only how many
        found = await _json(ctx, scope, "list-units", "--type=service", "--state=failed", "--output=json")
        return {"rows": [], "failed": len(found)}
    loaded = {u["unit"]: u for u in await _json(ctx, scope, "list-units", "--type=service", "--all", "--output=json")}
    files = await _files(ctx, scope)
    names = sorted(loaded.keys() | {u for u, s in files.items() if not u.endswith("@.service") and s != "alias"})
    facts = await _facts(ctx, scope, names)
    kind = "unit" if scope == "system" else "user_unit"
    # hundreds of cgroup files and thousands of rule checks: not in the event loop
    rows = await asyncio.to_thread(_rows, names, loaded, files, facts, kind, ctx.pc)
    failed = sum(row["active"] == "failed" for row in rows)
    rows = [r for r in rows if fits(r, q, state)]
    rows.sort(key=lambda r: (_ORDER.get(r["active"], 2), r["unit"].lower()))
    return {"rows": rows, "failed": failed}


async def timers(ctx, args) -> dict:
    listed = await _json(ctx, "system", "list-timers", "--all", "--output=json")
    states = {u["unit"]: u["active"]
              for u in await _json(ctx, "system", "list-units", "--type=timer", "--all", "--output=json")}
    files = await _files(ctx, "system", "timer")

    def when(value) -> int | None:
        return int(value / 1e6) if value else None
    return {"rows": [{"timer": t["unit"], "unit": t.get("activates") or "", "active": states.get(t["unit"], "inactive"),
                      "enabled": _enabled(t["unit"], files), "next": when(t.get("next")), "last": when(t.get("last"))}
                     for t in listed]}


async def user_op(ctx, args: dict) -> None:
    unit, op = args["unit"], args["op"]
    if not UNIT.fullmatch(unit):
        raise VpcError("bad_args", "The whole name of a service, socket, timer or path.")
    asked = f"Id,Names,LoadState,SuccessAction,{','.join(_PULLS)}"
    rc, out, _ = await _systemctl(ctx, "user", "show", "-p", asked, "--", unit)
    facts = _props(out)
    if rc != 0 or facts.get("LoadState", "not-found") == "not-found":
        raise VpcError("not_found", f"{ctx.pc} has no {unit}.")
    names = {unit, facts.get("Id", unit), *facts.get("Names", "").split()}
    along = None
    if op in ("stop", "restart", "disable"):
        rc, out, _ = await _systemctl(ctx, "user", "show", "-p", _STOPS, "--", unit, "*")
        along = protect.stop_map(out).get(facts.get("Id", unit)) if rc == 0 else None
    else:
        along = ()
    found = [protect.check("user_unit", name, op, ctx.pc, also=along) for name in names]
    if op in ("start", "restart") and (why := _ends_all(facts, "user")):
        found.append(("refuse", why))
    if worst := next((f for f in found if f and f[0] == "refuse"), next((f for f in found if f), None)):
        raise VpcError("refused", worst[1])                  # no protected action for a user service: no is no
    try:
        rc, _, err = await _systemctl(ctx, "user", "--no-ask-password", op, "--", unit, timeout=90)
    except VpcError as error:
        if error.code == "timeout":                 # only our systemctl was ended; systemd goes on with it
            raise VpcError("timeout", f"{unit} takes longer than 90 s. It goes on; look at it again soon.") from None
        raise
    if rc:
        _fail(err or f"systemctl {op} ended with {rc}.")
