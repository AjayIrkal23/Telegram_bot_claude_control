"""proc.signal_any, proc.protected, proc.nice_any. A process is its number and its start (field 22 of /proc/<pid>/stat):
numbers are given out again. It is held by a pidfd while we look, so the signal reaches that process or none."""
import asyncio
import ctypes
import os
import signal
from contextlib import contextmanager

from vpc.common import protect
from vpc.common.protocol import VpcError

from .common import may, out

PROC = "/proc"
_SIGNALS = {"term": signal.SIGTERM, "kill": signal.SIGKILL}
# by number, because not every Python has os.pidfd_open; both are the same on every architecture
_OPEN, _SEND = 434, 424
_libc = ctypes.CDLL(None, use_errno=True)


def _system(number: int, *args: int) -> int:
    made = _libc.syscall(number, *(ctypes.c_long(a) for a in args))
    if made < 0:
        raise OSError(ctypes.get_errno(), "")
    return made


def started(pid: int) -> int:
    with open(f"{PROC}/{pid}/stat", "rb") as file:
        return int(file.read().rsplit(b")", 1)[1].split()[19])      # behind the name, which may hold brackets


@contextmanager
def _held(args: dict):
    """The pidfd of exactly this process. The kernel gives none for 0 and below, which kill and renice would take for a
    group or for everything."""
    try:
        fd = _system(_OPEN, args["pid"], 0)
    except OSError:
        raise VpcError("not_found", "That program has ended.") from None
    try:
        try:
            same = started(args["pid"]) == args["start"]
        except (OSError, ValueError, IndexError):
            same = False
        if not same:
            raise VpcError("not_found", "That program has ended.")
        yield fd
    finally:
        os.close(fd)


async def end(rctx, args: dict, secret: dict) -> None:
    with _held(args) as fd:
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
            raise VpcError("not_found", "That program has ended.") from None


async def nice(rctx, args: dict, secret: dict) -> None:
    with _held(args):
        await out(rctx, ["renice", "-n", str(args["nice"]), "-p", str(args["pid"])])
