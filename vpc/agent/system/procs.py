"""The topic `procs`: the programs that run, the busiest 60 or what was searched for. Only /proc/<pid>/stat is read for
every program at every look; the rest (procinfo) is read once for each. A command line leaves the PC masked, and only
unlocked. With `top` only the first few come, without verdicts and commands: what the overview shows."""
import asyncio
import os
import threading

from ..context import VpcError
from . import procinfo, sysfs
from .sampler import Sampler

TOP, MOST = 60, 500                     # rows without and with a search
_BRIEF = 3.9                            # seconds an answer holds for the overview: every program is read half as often
_TICKS = os.sysconf("SC_CLK_TCK")
_PAGE = os.sysconf("SC_PAGE_SIZE")
_SORTS = {"cpu": lambda row: (-row["cpu"], -row["rss"], row["pid"]), "mem": lambda row: (-row["rss"], row["pid"]),
          "name": lambda row: (row["name"].lower(), row["pid"])}
_lock = threading.Lock()                # one collection at a time: the two kinds of viewers read in two threads


def forget() -> None:
    """For tests."""
    procinfo.forget()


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


def _take() -> dict:
    found = {int(pid): _stat(pid) for pid in os.listdir(sysfs.PROC) if pid.isdigit()}
    return {pid: stat for pid, stat in found.items() if stat}


def _busy(before: dict, now: dict, seconds: float) -> dict:
    """pid -> (stat, share of one core in per cent, as `top` counts it)."""
    out = {}
    for pid, stat in now.items():
        old = before.get(pid)
        ticks = stat[2] - old[2] if old and old[4] == stat[4] else 0
        out[pid] = (stat, round(max(ticks, 0) / _TICKS / seconds * 100, 1))
    return out


def sampler(clock=None, sleep=None) -> Sampler:
    return Sampler(_take, _busy, **({"clock": clock, "sleep": sleep} if clock else {}))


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
                needle = q.lower()
                rows = [r for r in rows
                        if any(needle in str(r.get(f, "")).lower() for f in ("name", "user", "pid", "cmd"))]
            rows = sorted(rows, key=_SORTS[sort])[:MOST if q and not top else most]
        if not top:
            if tree:
                rows += [row(pid) for pid in _ancestors(rows, every)]
            procinfo.verdicts(rows, pc, bool(q))
            procinfo.containers(rows)
        return len(every), rows


def _args(args: dict) -> tuple[str, str, bool, int]:
    sort, q, tree, top = args.get("sort", "cpu"), args.get("q", ""), args.get("tree", False), args.get("top", 0)
    if sort not in _SORTS or not isinstance(q, str) or len(q) > 100 or not isinstance(tree, bool) \
            or not isinstance(top, int) or not 0 <= top <= TOP:
        raise VpcError("bad_args", "sort is cpu, mem or name; q a short text; tree true or false; top up to 60.")
    return sort, q, tree, top


async def read(ctx, args) -> dict:
    sort, q, tree, top = _args(args)
    total, rows = await asyncio.to_thread(collect, sort, q, tree, top, ctx.unlocked, ctx.pc)
    if not top:
        await procinfo.restarting(ctx, rows)
    return {"total": total, "rows": rows}
