"""The topic `procs`: the programs that run, the busiest 60 or what was searched for. At a look only /proc/<pid>/stat
is read, of a resting program not even that every time; the rest (procinfo) is kept for each. A command line leaves the
PC masked, and only unlocked. With `top` only the first few come, without verdicts and commands: for the overview."""
import asyncio
import os
import threading
import time

from ..context import VpcError
from . import procinfo, sysfs
from .sampler import Sampler

TOP, MOST = 60, 500                     # rows without and with a search
_BRIEF = 3.9                            # seconds an answer holds for the overview: every program is read half as often
_STILL, _AGAIN = 4.0, 5.0               # seconds: what has not run for _STILL is read again only after _AGAIN
_TICKS = os.sysconf("SC_CLK_TCK")
_PAGE = os.sysconf("SC_PAGE_SIZE")
_SORTS = {"cpu": lambda row: (-row["cpu"], -row["rss"], row["pid"]), "mem": lambda row: (-row["rss"], row["pid"]),
          "name": lambda row: (row["name"].lower(), row["pid"])}
_lock = threading.Lock()                # one collection at a time: the two kinds of viewers read in two threads
_seen: dict[int, tuple] = {}            # pid -> (stat, when it was read, when it was last seen to have run)


def forget() -> None:
    """For tests."""
    global _seen
    _seen = {}
    procinfo.forget()


def reread(pid: int) -> None:
    """After an action on a program: it counts as one that just ran, so the next look reads it and shows the change."""
    if old := _seen.get(pid):
        _seen[pid] = (old[0], old[1], old[1])


def _stat(pid: str):
    """(name of the kernel, parent, processor ticks, nice, start, resident pages), None when it has ended. Read with the
    plain calls: a thousand of these at every look, and they cost a third less."""
    try:
        fd = os.open(sysfs.proc(pid, "stat"), os.O_RDONLY)
        try:
            raw = os.read(fd, 1024)
        finally:
            os.close(fd)
        name, _, rest = raw.partition(b"(")[2].rpartition(b")")
        f = rest.split()
        return name.decode("utf-8", "replace"), int(f[1]), int(f[11]) + int(f[12]), int(f[16]), int(f[19]), int(f[21])
    except (OSError, IndexError, ValueError):
        return None


def _take(now: float) -> dict:
    """pid -> (stat, when it was read, when it last ran). The kernel writing /proc/<pid>/stat is what this page costs,
    and most programs only wait: one that has not run for a while keeps its last reading for a few seconds. A new one is
    read at once; one that wakes up shows at the latest at the first look after _AGAIN."""
    global _seen
    found = {}
    for name in os.listdir(sysfs.PROC):
        if not name.isdigit():
            continue
        pid = int(name)
        old = _seen.get(pid)
        if old and old[1] - old[2] >= _STILL and now - old[1] < _AGAIN:
            found[pid] = old
        elif stat := _stat(name):
            same = old and (old[0][0], old[0][2], old[0][4]) == (stat[0], stat[2], stat[4])     # name, ticks, start
            found[pid] = (stat, now, old[2] if same else now)
    _seen = found
    return found


def _busy(before: dict, now: dict, _seconds: float) -> dict:
    """pid -> (stat, share of one core in per cent, as `top` counts it), over the time since it was read before."""
    out = {}
    for pid, (stat, at, _) in now.items():
        old = before.get(pid)
        share = 0.0
        if old and old[0][4] == stat[4] and at > old[1]:
            share = max(stat[2] - old[0][2], 0) / _TICKS / (at - old[1]) * 100
        out[pid] = (stat, round(share, 1))
    return out


def sampler(clock=time.monotonic, sleep=time.sleep) -> Sampler:
    return Sampler(lambda: _take(clock()), _busy, clock=clock, sleep=sleep)


SAMPLER = sampler()


def _ancestors(chosen: list[dict], every: dict) -> list[int]:
    have = {row["pid"] for row in chosen}
    add = []
    for row in chosen:
        parent = row["ppid"]
        while parent in every and parent not in have:
            have.add(parent)
            add.append(parent)
            parent = every[parent][0][1]
    return add


def fits(row: dict, q: str) -> bool:
    """The page narrows its last list by the same rule while this one reads: web/src/areas/system/fits.ts."""
    return any(q.lower() in str(row.get(field, "")).lower() for field in ("name", "user", "pid", "cmd"))


def collect(sort: str, q: str, tree: bool, top: int, unlocked: bool, pc: str) -> tuple[int, list[dict]]:
    """`top` 0: all that the page shows."""
    with _lock:
        every = SAMPLER.read(_BRIEF) if top else SAMPLER.read()
        procinfo.prune({(pid, stat[4]) for pid, (stat, _) in every.items()})
        commands = unlocked and not top

        def row(pid: int) -> dict:
            stat, cpu = every[pid]
            found = procinfo.info(pid, stat[0], stat[4])
            made = {"pid": pid, "ppid": stat[1], "start": stat[4], "name": found["name"],
                    "user": procinfo.user(found["uid"]), "cpu": cpu, "rss": stat[5] * _PAGE, "nice": stat[3],
                    "unit": found["unit"], "own": found["uid"] == os.getuid()}
            if commands and (cmd := procinfo.command(found)):
                made["cmd"] = cmd
            return made

        most = top or TOP
        if not q and sort != "name":
            # only the figures pick the rows; names and commands are read for those alone
            key = (lambda p: (-every[p][1], -every[p][0][5], p)) if sort == "cpu" else (lambda p: (-every[p][0][5], p))
            rows = [row(pid) for pid in sorted(every, key=key)[:most]]
        else:
            rows = [row(pid) for pid in every]
            if q:
                rows = [r for r in rows if fits(r, q)]
            # the program with exactly this number first: the process sheet asks by it whether it has ended
            rows = sorted(rows, key=lambda r: (str(r["pid"]) != q, *_SORTS[sort](r)))[:MOST if q and not top else most]
        if not top:
            if tree:
                rows += [row(pid) for pid in _ancestors(rows, every)]
            procinfo.verdicts(rows, pc, bool(q))
            procinfo.containers(rows)
        return len(every), rows


def _args(args: dict) -> tuple[str, str, bool, int]:
    sort, q, tree, top = args.get("sort", "cpu"), args.get("q", ""), args.get("tree", False), args.get("top", 0)
    if not isinstance(sort, str) or sort not in _SORTS or not isinstance(q, str) or len(q) > 100 \
            or not isinstance(tree, bool) or not isinstance(top, int) or not 0 <= top <= TOP:
        raise VpcError("bad_args", "sort is cpu, mem or name; q a short text; tree true or false; top up to 60.")
    return sort, q, tree, top


async def read(ctx, args) -> dict:
    sort, q, tree, top = _args(args)
    total, rows = await asyncio.to_thread(collect, sort, q, tree, top, ctx.unlocked, ctx.pc)
    if not top:
        await procinfo.restarting(ctx, rows)
    return {"total": total, "rows": rows}
