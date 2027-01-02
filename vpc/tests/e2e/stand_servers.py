"""The tmux servers of a stand outlive its programs: a server leaves its parent. A stand ends its own at its end, and the
next start ends those of stands that live no more, which a killed run leaves behind. No other tmux is touched."""
import fcntl
import os
import re
import signal
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

BASE = Path("/tmp")             # every stand has its folder here, whatever TMPDIR says: a gone folder is then a sure sign
SOCKETS = BASE / f"tmux-{os.getuid()}"                          # where `tmux -L` puts its socket files
MARK = "lives"                  # held by the stand's process as long as it runs; the system frees it however that ends
CLAUDE = re.compile(r"vpce-(vpce[a-z0-9_]+)-")              # the socket of a stand's claude parts: vpce-<folder>-<pc>


def hold(folder: Path):
    """The mark of a living stand: kept open until its end."""
    mark = open(folder / MARK, "w")
    fcntl.flock(mark, fcntl.LOCK_EX)
    return mark


def dead(folder: Path) -> bool:
    """Its folder is gone, or nobody holds its mark. A folder without one is left alone: the stand in it may run."""
    if not folder.exists():
        return True
    try:
        with open(folder / MARK) as mark:
            fcntl.flock(mark, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def folder_of(argv: list[str], tmpdir: str) -> Path | None:
    """The folder of the stand that a tmux serves, by its -S or -L, else by its TMUX_TMPDIR; None: it is no stand's."""
    flag, value = next((pair for pair in zip(argv, argv[1:]) if pair[0] in ("-S", "-L")), ("", ""))
    if flag == "-L" and (named := CLAUDE.match(value)):
        return BASE / named[1]
    place = value if flag == "-S" else tmpdir
    return BASE / Path(place).relative_to(BASE).parts[0] if place.startswith(f"{BASE}/vpce") else None


def running() -> dict[int, Path]:
    """{process id: the folder of its stand} of each tmux of this user that serves a stand."""
    found = {}
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            argv = (proc / "cmdline").read_text(errors="replace").split("\0")
            if Path(argv[0]).name != "tmux" or proc.stat().st_uid != os.getuid():
                continue
            env = (proc / "environ").read_text(errors="replace").split("\0")
        except OSError:
            continue
        tmpdir = next((line.partition("=")[2] for line in env if line.startswith("TMUX_TMPDIR=")), "")
        if folder := folder_of(argv, tmpdir):
            found[int(proc.name)] = folder
    return found


def end(stale: Callable[[Path], bool]) -> None:
    """Ends each tmux of a stand whose folder `stale` says yes to, by its own process id, and waits until it is gone. Then
    takes away the socket files of its claude parts, which tmux leaves."""
    left = {pid for pid, folder in running().items() if stale(folder)}
    for how in (signal.SIGTERM, signal.SIGKILL):
        for pid in left:
            with suppress(ProcessLookupError):
                os.kill(pid, how)
        until = time.monotonic() + 5
        while left and time.monotonic() < until:
            time.sleep(0.05)
            left.intersection_update(running())
    for file in SOCKETS.glob("vpce-*"):
        if (named := CLAUDE.match(file.name)) and stale(BASE / named[1]):
            file.unlink(missing_ok=True)
