"""`proc.signal`, `proc.nice`, `proc.ionice`: the owner's own programs. A program is its number and its start (field 22
of /proc/<pid>/stat), because numbers are given out again; a pidfd holds it while it is looked at, so a signal reaches
that program or none. Other users' programs are vpc-root's (`proc.signal_any`)."""
import asyncio
import ctypes
import os
import signal
from contextlib import contextmanager

from ...common import protect
from ..context import VpcError
from . import procs

_SIGNALS = {"term": signal.SIGTERM, "kill": signal.SIGKILL}
_OPEN, _SEND = 434, 424                 # by number: not every Python has os.pidfd_open; same on every architecture
_GONE = "That program has ended."
_OTHERS = "That program belongs to another user."


def _system(number: int, *args: int) -> int:
    made = ctypes.CDLL(None, use_errno=True).syscall(number, *(ctypes.c_long(a) for a in args))
    if made < 0:
        raise OSError(ctypes.get_errno(), "")
    return made


def _fields(pid: int) -> list[bytes]:
    """/proc/<pid>/stat from field 3 on: behind the name, which may hold brackets."""
    with open(f"/proc/{pid}/stat", "rb") as file:
        return file.read().rsplit(b")", 1)[1].split()


def started(pid: int) -> int:
    return int(_fields(pid)[19])


def _over(fields: list[bytes]) -> bool:
    """Ended, only not collected by its parent: Linux takes a signal for it and does nothing. With more threads only
    the first one has ended."""
    return fields[0] == b"Z" and int(fields[17]) < 2


def _threads(pid: int) -> set[int]:
    try:
        return {int(thread) for thread in os.listdir(f"/proc/{pid}/task")}
    except OSError:
        return set()


@contextmanager
def held(args: dict):
    """The pidfd of exactly this program, when it is the owner's."""
    try:
        if not 0 < args["pid"] < 2**31:             # 0 and below are groups or everything for kill and renice
            raise ProcessLookupError
        fd = _system(_OPEN, args["pid"], 0)
    except OSError:
        raise VpcError("not_found", _GONE) from None
    try:
        try:
            fields = _fields(args["pid"])
            same = int(fields[19]) == args["start"] and not _over(fields)
            owner = os.stat(f"/proc/{args['pid']}").st_uid
        except (OSError, ValueError, IndexError):
            same, owner = False, None
        if not same:
            raise VpcError("not_found", _GONE)
        if owner != os.getuid():
            raise VpcError("refused", _OTHERS)
        yield fd
    finally:
        os.close(fd)


async def signal_(ctx, args: dict) -> None:
    with held(args) as fd:
        # the whole process table and Docker's list: not in the event loop
        found = await asyncio.to_thread(protect.check_pid, args["pid"], ctx.pc)
        if found:
            level, why = found
            if level == "refuse":
                raise VpcError("refused", why)
            raise VpcError("need_danger", why, {"why": why, "act": "proc.protected", "args": args})
        try:
            _system(_SEND, fd, _SIGNALS[args["sig"]], 0, 0)
        except ProcessLookupError:
            raise VpcError("not_found", _GONE) from None


async def nice(ctx, args: dict) -> None:
    """Linux keeps a priority for each thread: with the program's number alone only its first one changes. A thread
    that is lower already stays there."""
    pid, wanted = args["pid"], args["nice"]
    with held(args):
        try:
            os.setpriority(os.PRIO_PROCESS, pid, wanted)
        except PermissionError:
            raise VpcError("refused", "Only a higher number, a lower priority, can be set here.") from None
        except ProcessLookupError:
            raise VpcError("not_found", _GONE) from None
        done = {pid}
        for _ in range(3):                      # one not reached yet may just have started another
            for thread in _threads(pid) - done:
                try:
                    if os.getpriority(os.PRIO_PROCESS, thread) < wanted:
                        os.setpriority(os.PRIO_PROCESS, thread, wanted)
                except (ProcessLookupError, PermissionError):
                    pass
                done.add(thread)
        procs.reread(pid)                       # it may only wait, and the list would go on showing the old number


async def ionice(ctx, args: dict) -> None:
    """Each thread has its own class here too. `-t`: one that has ended meanwhile does not matter."""
    words = ["-c", "3"] if args["class"] == "idle" else ["-c", "2", "-n", "4"]
    pid = args["pid"]
    with held(args):
        rc, _, err = await ctx.run(["ionice", *words, "-p", str(pid)], timeout=10)
        if rc == 0 and (others := sorted(_threads(pid) - {pid})):
            rc, _, err = await ctx.run(["ionice", "-t", *words, "-p", *map(str, others)], timeout=10)
    if rc:
        raise VpcError("failed", err.strip()[:200] or "ionice did not work.")
