"""What may not be stopped, removed or ended from afar, and what needs the PIN (contracts 10.2).

check() answers None, ("danger", why): only the ...protected action does it, or ("refuse", why): no button does it.
Where it cannot find out what something is, it answers with the stricter level."""
import http.client
import json
import os
import re
import socket
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path

from .protect_rules import (APP, CONTAINER, DESKTOP, DESKTOP_SHARED, PACKAGE, PACKAGES, RULES, SHARED_PACKAGES,
                            UNITS, UNKNOWN)
from .protect_rules import GIRNI_DEPENDS as GIRNI_DEPENDS  # for power.impact

PCS = Path(__file__).resolve().parents[1] / "pcs.json"
_RANK = {"danger": 1, "refuse": 2}
_SUFFIX = re.compile(r"\.(service|socket|timer|target|mount|automount|path|scope|slice|swap|device)$")
_ALIASES = {"sshd.service": "ssh.service", "gdm3.service": "gdm.service",
            "dbus-org.freedesktop.resolve1.service": "systemd-resolved.service"}
_STOPPING = ("stop", "restart", "disable", "mask")
_STOP_KEYS = ("RequiredBy", "RequisiteOf", "BoundBy", "ConsistsOf", "PropagatesStopTo")
_DOCKER_ID = re.compile(r"docker[-/]([0-9a-f]{64})")
_BUS_UNITS = ("dbus.service", "dbus-broker.service")
_BUS = ("dbus-daemon", "dbus-broker", "dbus-broker-launch")


@lru_cache
def _listed(pc: str) -> dict:
    """The PC's entry in pcs.json, {} when there is none."""
    try:
        return next(p for p in json.loads(PCS.read_text()) if p["name"] == pc)
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        return {}


def is_shared(pc: str) -> bool:
    """A PC that the list does not name counts as shared."""
    return _listed(pc).get("shared") is not False


def shared_pcs() -> list[str]:
    """The PCs where others can log in. Each runs the bot, so each holds its token (security.md 1)."""
    try:
        return [p["name"] for p in json.loads(PCS.read_text()) if p.get("shared") is not False]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ["a shared PC"]


def system_of(pc: str) -> str:
    """"linux" or "windows" (contracts 24); an entry without it counts as linux."""
    return _listed(pc).get("system", "linux")


def _strictest(found) -> tuple[str, str] | None:
    return max((f for f in found if f), key=lambda f: _RANK[f[0]], default=None)


def _unit(name: str) -> str:
    name = name if _SUFFIX.search(name) else f"{name}.service"
    return _ALIASES.get(name, name)


def _fits(kind: str, name: str, pattern: str) -> bool:
    if kind in UNITS:
        return fnmatchcase(name, _unit(pattern))
    # the kernel keeps 15 characters of a program's name: a name cut like that counts as the long one
    return fnmatchcase(name, pattern) or (kind == "process" and len(name) == 15 and pattern.startswith(name))


def _match(kind: str, name: str, op: str, pc: str) -> tuple[str, str] | None:
    shared, found = is_shared(pc), []
    for names, kinds, ops, shared_only, level, why in RULES:
        if kind in kinds and (ops is None or op in ops) and (shared or not shared_only) \
                and any(_fits(kind, name, pattern) for pattern in names):
            if why == DESKTOP and shared:
                why += DESKTOP_SHARED
            found.append((level, why.replace("{pc}", pc)))
    return _strictest(found)


def check(kind: str, name: str, op: str, pc: str, also=()) -> tuple[str, str] | None:
    """kind: unit, user_unit, container (name, and its compose project in `also`), process, package.
    op: an op of the actions, "signal", or "remove" for a package. also: for a unit what stops along with it, its
    entry of stop_map(); None when that could not be read."""
    if kind == "package":
        name = name.split(":")[0]
        if op == "remove" and (name in PACKAGES or (is_shared(pc) and name in SHARED_PACKAGES)):
            return "refuse", PACKAGE.replace("{pc}", pc).replace("{name}", name)
        return None
    normal = _unit if kind in UNITS else str
    found = [_match(kind, normal(name), op, pc)]
    if also is None:
        if kind in UNITS and op in _STOPPING and is_shared(pc):
            found.append(("danger", UNKNOWN.replace("{pc}", pc)))
    else:
        found += [_match(kind, normal(other), op, pc) for other in also]
    return _strictest(found)


def stop_map(text: str) -> dict[str, set[str]]:
    """unit -> the services that end with it, from `systemctl show -p Id,RequiredBy,RequisiteOf,BoundBy,
    ConsistsOf,PropagatesStopTo -- <units>`, followed to the end."""
    units = {}
    for block in text.split("\n\n"):
        props = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        if "Id" in props:
            units[props["Id"]] = [name for key in _STOP_KEYS for name in props.get(key, "").split()]
    out = {}
    for unit, direct in units.items():
        seen, todo = set(), list(direct)
        while todo:
            name = todo.pop()
            if name != unit and name not in seen:
                seen.add(name)
                todo += units.get(name, ())
        out[unit] = {name for name in seen if name.endswith(".service")}
    return out


def docker_names(path: str = "/var/run/docker.sock") -> dict[str, tuple[str, str]]:
    """container id -> (name, compose project). Only these are read: the rest of Docker's answers holds secrets."""
    conn = http.client.HTTPConnection("docker", timeout=3)
    conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        conn.sock.settimeout(3)
        conn.sock.connect(path)
        conn.request("GET", "/containers/json")
        answer = conn.getresponse()
        if answer.status != 200:
            raise OSError(f"Docker answered {answer.status}")
        return {c["Id"]: ((c.get("Names") or [""])[0].lstrip("/"),
                          (c.get("Labels") or {}).get("com.docker.compose.project", ""))
                for c in json.load(answer)}
    finally:
        conn.close()


def _read(path: str) -> bytes:
    with open(path, "rb") as file:
        return file.read()


def _children(proc: str) -> dict[int, list[int]]:
    tree: dict[int, list[int]] = {}
    for entry in os.listdir(proc):
        if entry.isdigit():
            try:
                parent = int(_read(f"{proc}/{entry}/stat").rsplit(b")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                continue
            tree.setdefault(parent, []).append(int(entry))
    return tree


def _facts(proc: str, pid: int) -> tuple[list[str], set[str], str]:
    """argv, the three names of 10.2 and the cgroup path. Never the name in stat, which is cut."""
    args = [a.decode(errors="replace") for a in _read(f"{proc}/{pid}/cmdline").split(b"\0")]
    names = {args[0], os.path.basename(args[0])}
    try:
        names.add(os.path.basename(os.readlink(f"{proc}/{pid}/exe").removesuffix(" (deleted)")))
    except OSError:
        pass                            # another user's program: the command line still names it
    for line in _read(f"{proc}/{pid}/cgroup").decode(errors="replace").splitlines():
        hierarchy, controllers, path = line.split(":", 2)
        if hierarchy == "0" or controllers == "name=systemd":
            return args, names - {""}, path
    raise ValueError("no cgroup")


def check_pids(pids, pc: str, proc: str = "/proc", containers=docker_names) -> dict[int, tuple[str, str]]:
    """check_pid() for many at once, with one look at the process table and at Docker."""
    tree, shared = _children(proc), is_shared(pc)
    parents = {child: parent for parent, kids in tree.items() for child in kids}

    @lru_cache(None)
    def boxes() -> dict:
        try:
            return containers()
        except Exception:               # silent for whatever reason: the stricter answer below
            return {}

    @lru_cache(None)
    def own(pid: int) -> tuple[str, str] | None:
        if pid == 1:
            return "refuse", APP
        try:
            args, names, path = _facts(proc, pid)
        except (OSError, ValueError):
            return ("danger", UNKNOWN.replace("{pc}", pc)) if os.path.exists(f"{proc}/{pid}") else None
        found = [check("process", name, "signal", pc) for name in names]
        # the innermost unit; a slice is one too, and init.scope only says "the manager of the unit around it"
        unit = next((part for part in reversed(path.split("/"))
                     if part.endswith((".service", ".scope", ".slice")) and part != "init.scope"), "")
        # Claude sessions live in the bot's cgroup and must stay endable: only the bot itself counts
        if unit == "claude-rc-bot.service":
            parent = parents.get(pid)
            if not (any(os.path.basename(a) == "bot.py" for a in args[1:])
                    and (parent == 1 or "systemd" in _parent_names(parent))):
                unit = ""
        # D-Bus also starts ordinary programs in its own cgroup: of those, only the bus itself holds the session
        if unit in _BUS_UNITS and names and not any(name.lstrip("@") in _BUS for name in names):
            unit = ""
        if unit:
            found.append(check("unit", unit, "signal", pc))
        if box := _DOCKER_ID.search(path):
            if known := boxes().get(box[1]):
                found.append(check("container", known[0], "signal", pc, also=[known[1]]))
            elif shared:
                found.append(("danger", CONTAINER))
        return _strictest(found)

    def _parent_names(pid: int | None) -> set[str]:
        try:
            return _facts(proc, pid)[1]
        except (OSError, ValueError):
            return set()

    out = {}
    for pid in pids:
        # a process is as protected as the strictest of itself and everything it started
        worst, seen, todo = None, set(), [pid]
        while todo and not (worst and worst[0] == "refuse"):
            current = todo.pop()
            if current not in seen:
                seen.add(current)
                worst = _strictest((worst, own(current)))
                todo += tree.get(current, ())
        if worst:
            out[pid] = worst
    return out


def check_pid(pid: int, pc: str, proc: str = "/proc", containers=docker_names) -> tuple[str, str] | None:
    return check_pids([pid], pc, proc, containers).get(pid)
