"""Programs of this PC, read from /proc: a tree of them and how it is ended, and one at a time across programs."""
from __future__ import annotations

import asyncio
import fcntl
import os
from contextlib import asynccontextmanager
from pathlib import Path


def descendants(pid: int) -> list[int]:
    """All live descendant pids of `pid` (children first found, deepest last), read from /proc."""
    kids: dict[int, list[int]] = {}
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text().rsplit(")", 1)[1].split()
            kids.setdefault(int(fields[1]), []).append(int(stat.parent.name))
        except (OSError, IndexError, ValueError):
            continue
    out, todo = [], [pid]
    while todo:
        for c in kids.get(todo.pop(), []):
            out.append(c)
            todo.append(c)
    return out


def _stat(pid: int) -> list[str]:
    """The fields of /proc/<pid>/stat from the state on; empty when the process is gone."""
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    except (OSError, IndexError):
        return []


def started(pid: int) -> str | None:
    """Start time of `pid` (/proc stat field 22), None if gone: tells a live process from a reused pid. An ended
    process that its parent has not collected is gone too: tmux 3.2 leaves some, and a stop waited for them."""
    fields = _stat(pid)
    return fields[19] if len(fields) > 19 and fields[0] != "Z" else None


def uncollected(pid: int) -> bool:
    """Whether it has ended and its parent has not asked with what."""
    return _stat(pid)[:1] == ["Z"]


def alive(snapshot: dict[int, str | None]) -> list[int]:
    return [p for p, t in snapshot.items() if t is not None and started(p) == t]


async def wait_gone(snapshot: dict[int, str | None], seconds: float) -> bool:
    for _ in range(int(seconds * 2)):
        if not alive(snapshot):
            return True
        await asyncio.sleep(0.5)
    return not alive(snapshot)


def with_children(pid: int) -> dict[int, str | None]:
    return {p: started(p) for p in (pid, *descendants(pid))}


def signal_all(snapshot: dict[int, str | None], number: int) -> None:
    for p in alive(snapshot):
        try:
            os.kill(p, number)
        except ProcessLookupError:
            pass


def drop(program: asyncio.subprocess.Process) -> None:
    """Ends a program that has not answered in time, without waiting: a child of its own, or the tmux server, to which tmux
    hands its output, would hold the pipe open."""
    if program.returncode is None:
        program.kill()
        program._transport.close()


@asynccontextmanager
async def alone(file: Path):
    """One at a time for whoever names `file`, over all processes: the chat and the app are two. The lock goes with the process that
    holds it, however that one ends. Its empty file stays: with a new file under the same name, a second one could get in."""
    file.parent.mkdir(mode=0o700, exist_ok=True)   # tmux's own folder, which is not there before its first server
    lock = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                await asyncio.sleep(0.2)
        yield
    finally:
        os.close(lock)
