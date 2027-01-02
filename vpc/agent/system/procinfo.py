"""What a program is, beside its figures: name, owner, unit, container, command line (kept for 30 s), whether it is
protected, and whether systemd would start it again. A verdict costs a look at the whole process table (20 ms), so it is
asked at most every 10 s, at once for a search; the PC asks it anew before it signals anything."""
import os
import pwd
import re
import time
from functools import lru_cache

from ...common import mask, protect
from ..context import VpcError
from . import sysfs

_CMD = 2000                             # characters of a command line
_INFO_FOR = 30                          # seconds: a program can put another in its place, or be moved to a unit
_JUDGE_FOR = 30                         # seconds a protection verdict is shown before it is asked again
_JUDGE_EVERY = 10                       # seconds between two looks for verdicts, unless one is searched for
_RESTART_FOR = 60
_DOCKER = re.compile(r"docker[-/]([0-9a-f]{64})")
_KERNEL = "That is a part of the kernel. It cannot be ended."        # as vpc-root says it, before anybody tries

known: dict[tuple[int, int], dict] = {}             # (pid, start) -> what `info` read
_judged: dict[tuple[int, int, str], tuple] = {}
_judged_at = -_JUDGE_EVERY
_restarts: dict[tuple[str, bool], tuple[float, bool]] = {}


def forget() -> None:
    """For tests: everything that is kept between looks."""
    global _judged_at
    known.clear()
    _judged.clear()
    _restarts.clear()
    _judged_at = -_JUDGE_EVERY


def prune(alive: set[tuple[int, int]]) -> None:
    for key in known.keys() - alive:
        del known[key]
    for key in [k for k in _judged if (k[0], k[1]) not in alive]:
        del _judged[key]


@lru_cache(256)
def user(uid: int) -> str:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def _name(comm: str, argv: list[str]) -> str:
    """The program's own name where it says one that the kernel cut to 15 characters, else the kernel's."""
    base = os.path.basename(argv[0].split(" ")[0] if argv else "").rstrip(":")
    return base if base.startswith(comm) else comm


def info(pid: int, comm: str, start: int) -> dict:
    """`comm`: the kernel's name, read at every look. `exec` keeps number and start, but gives another name."""
    found, now = known.get((pid, start)), time.monotonic()
    if found and found["comm"] == comm and now - found["at"] < _INFO_FOR:
        return found
    try:
        with open(sysfs.proc(pid, "cmdline"), "rb") as file:
            argv = [part.decode("utf-8", "replace") for part in file.read(64 * 1024).split(b"\0")]
        uid = os.stat(sysfs.proc(pid)).st_uid
    except OSError:
        argv, uid = [], -1
    while argv and not argv[-1]:
        argv.pop()
    groups = sysfs.text(sysfs.proc(pid, "cgroup"), "").splitlines()
    path = next((line.split(":", 2)[2] for line in groups if line.startswith("0::")), "")
    unit = next((part for part in reversed(path.split("/"))
                 if part.endswith((".service", ".scope")) and part != "init.scope"), "")
    box = _DOCKER.search(path)
    # whose systemd keeps it: "" the PC's, "mine", or another user's, which this app cannot ask
    manager = "mine" if f"/user@{os.getuid()}.service/" in path else "other" if "/user@" in path else ""
    found = known[(pid, start)] = {"argv": argv, "uid": uid, "name": _name(comm, argv), "unit": unit, "comm": comm,
                                   "at": now, "manager": manager, "box": box[1] if box else None}
    return found


def command(found: dict) -> str:
    """The command line with every secret hidden. Masked first, cut after."""
    if "cmd" not in found:
        found["cmd"] = mask.command(found["argv"])[:_CMD]
    return found["cmd"]


def verdicts(rows: list[dict], pc: str, searched: bool) -> None:
    global _judged_at
    now = time.monotonic()
    stale = {row["pid"] for row in rows
             if now - _judged.get((row["pid"], row["start"], pc), (-_JUDGE_FOR,))[0] >= _JUDGE_FOR}
    missing = any((row["pid"], row["start"], pc) not in _judged for row in rows)
    if stale and (now - _judged_at >= _JUDGE_EVERY or (searched and missing)):
        found = protect.check_pids(stale, pc, sysfs.PROC, protect.docker_names)
        _judged_at = now
        for row in rows:
            if row["pid"] in stale:
                _judged[(row["pid"], row["start"], pc)] = (now, found.get(row["pid"]))
    for row in rows:
        if 2 in (row["pid"], row["ppid"]):          # kthreadd and its threads: no signal does anything to them
            row["protect"] = ["refuse", _KERNEL]
        elif verdict := _judged.get((row["pid"], row["start"], pc), (0, None))[1]:
            row["protect"] = list(verdict)


def containers(rows: list[dict]) -> None:
    boxes = [(row, known.get((row["pid"], row["start"]), {}).get("box")) for row in rows]
    if not any(box for _, box in boxes):
        return
    try:
        names = protect.docker_names()
    except Exception:                       # Docker is silent: the rows stand without the chip
        return
    for row, box in boxes:
        if found := names.get(box):
            row["container"] = {"id": box, "name": found[0]}


async def restarting(ctx, rows: list[dict]) -> None:
    """Marks the rows of a service that systemd starts again, so that the app offers to stop the service instead."""
    services = {}
    for row in rows:
        unit, manager = row["unit"], known.get((row["pid"], row["start"]), {}).get("manager", "other")
        if manager != "other" and unit.endswith(".service") and not unit.startswith(("user@", "user-runtime-dir@")):
            mine = manager == "mine"
            # A Claude session in the bot's service may be ended, its service may not: no offer that the PC would refuse.
            if (protect.check("user_unit" if mine else "unit", unit, "stop", ctx.pc) or ("",))[0] != "refuse":
                services[row["pid"]] = (unit, mine)
    now = time.monotonic()
    for mine in (False, True):
        units = sorted({unit for unit, user_unit in services.values() if user_unit == mine
                        and now - _restarts.get((unit, mine), (-_RESTART_FOR, False))[0] >= _RESTART_FOR})
        if not units:
            continue
        argv = ["systemctl", *(["--user"] if mine else []), "show", "-p", "Id,Restart", "--", *units]
        try:
            rc, out, _ = await ctx.run(argv, env=await ctx.env() if mine else None, timeout=10)
        except VpcError:                    # a busy systemd: the list stands without the mark
            continue
        found = {}
        for block in out.split("\n\n") if rc == 0 else []:
            props = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
            if "Id" in props:
                found[props["Id"]] = props.get("Restart", "no") != "no"
        for unit in units:
            _restarts[(unit, mine)] = (now, found.get(unit, False))
    for row in rows:
        service = services.get(row["pid"])
        if service and _restarts.get(service, (0, False))[1]:
            row["service"] = {"unit": service[0], "user": service[1]}
