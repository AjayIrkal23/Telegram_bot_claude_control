"""proc.signal_any, proc.protected, proc.nice_any. A process is its number and its start (field 22 of /proc/<pid>/stat):
numbers are given out again. It is held by a pidfd while we look, so the signal reaches that process or none."""
import asyncio
import ctypes
import os
import re
import signal
from contextlib import contextmanager

from vpc.common import protect
from vpc.common.protocol import VpcError

from .common import last, may

PROC = "/proc"
ENDED = "That program has ended."
_KERNEL = 0x00200000            # PF_KTHREAD among the flags of field 9
_SIGNALS = {"term": signal.SIGTERM, "kill": signal.SIGKILL}
# by number, because not every Python has os.pidfd_open; both are the same on every architecture
_OPEN, _SEND = 434, 424
_libc = ctypes.CDLL(None, use_errno=True)


def _system(number: int, *args: int) -> int:
    made = _libc.syscall(number, *(ctypes.c_long(a) for a in args))
    if made < 0:
        raise OSError(ctypes.get_errno(), "")
    return made


def _fields(pid: int) -> list[bytes]:
    """/proc/<pid>/stat from field 3 on: behind the name, which may hold brackets."""
    with open(f"{PROC}/{pid}/stat", "rb") as file:
        return file.read().rsplit(b")", 1)[1].split()


def started(pid: int) -> int:
    return int(_fields(pid)[19])


def _takes_signals(pid: int) -> None:
    """Linux takes a signal for these two as well and does nothing with it."""
    try:
        fields = _fields(pid)
    except OSError:
        raise VpcError("not_found", ENDED) from None
    if fields[0] == b"Z" and int(fields[17]) < 2:       # with more threads only the first one has ended
        raise VpcError("not_found", ENDED)
    if int(fields[6]) & _KERNEL:
        raise VpcError("refused", "That is a part of the kernel. It cannot be ended.")


@contextmanager
def _held(args: dict):
    """The pidfd of exactly this process. The kernel gives none for 0 and below, which kill and renice would take for a
    group or for everything."""
    try:
        fd = _system(_OPEN, args["pid"], 0)
    except OSError:
        raise VpcError("not_found", ENDED) from None
    try:
        try:
            same = started(args["pid"]) == args["start"]
        except (OSError, ValueError, IndexError):
            same = False
        if not same:
            raise VpcError("not_found", ENDED)
        yield fd
    finally:
        os.close(fd)


async def end(rctx, args: dict, secret: dict) -> None:
    with _held(args) as fd:
        _takes_signals(args["pid"])
        # a docker socket and the whole process table: not in the event loop
        found = await asyncio.to_thread(protect.check_pid, args["pid"], rctx.config.pc)
        may(rctx, found, "proc.protected", args)
        sig = _SIGNALS[args["sig"]]
        if rctx.config.record:                          # test mode: written down, not sent
            await rctx.run(["kill", "-s", sig.name.removeprefix("SIG"), "--", str(args["pid"])])
            return
        try:
            _system(_SEND, fd, sig, 0, 0)
        except ProcessLookupError:
            raise VpcError("not_found", ENDED) from None


async def nice(rctx, args: dict, secret: dict) -> None:
    with _held(args):
        try:        # Linux keeps a priority for each thread: with the program's number alone only its first one changes
            threads = sorted(os.listdir(f"{PROC}/{args['pid']}/task"), key=int)
        except OSError:
            threads = [str(args["pid"])]
        rc, _, err = await rctx.run(["renice", "-n", str(args["nice"]), "-p", *threads])
        gone = re.findall(r"^.* for (\d+) .*: No such process$", err, re.M)      # threads that have ended meanwhile
        wrong = [line for line in err.splitlines() if not line.endswith("No such process")]
        if rc != 0 and (wrong or not err):
            raise VpcError("failed", last("\n".join(wrong), "renice did not work."))
        if set(gone) >= set(threads):
            raise VpcError("not_found", ENDED)
