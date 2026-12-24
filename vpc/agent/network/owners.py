"""Whose a socket is: the path of its control group, and, where the group alone does not say it, the program that holds
it. Programs are looked into only in the group of a new socket, those that held one before first, and each socket once.
A program of another user cannot be looked into; its socket keeps the name of its group."""
import os
import time
from pathlib import Path

CGROUP = "/sys/fs/cgroup"
PROC = "/proc"
WALK_WAIT = 10.0


class Groups:
    """The id of a control group is the inode of its folder, so the folders are walked when an id is new."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.paths, self.walked = clock, {}, None

    def path(self, ident: int) -> str:
        if ident not in self.paths and (self.walked is None or self.clock() - self.walked >= WALK_WAIT):
            self.walked = self.clock()
            self.paths = {}
            for folder, _, _ in os.walk(CGROUP):
                try:
                    self.paths[os.stat(folder).st_ino] = folder[len(CGROUP):] or "/"
                except OSError:
                    continue                            # it ended while the folders were walked
        return self.paths.get(ident, "")


def _text(path: str) -> str:
    try:
        return Path(path).read_text("utf-8", "replace")
    except OSError:
        return ""


class Owners:
    def __init__(self):
        self.names: dict[int, str] = {}                 # inode of a socket -> program, "" when it cannot be told
        self.holders: set[str] = set()                  # programs that held a socket: looked into first

    def _look(self, group: str, wanted: set[int]) -> None:
        pids = _text(f"{CGROUP}{group}/cgroup.procs").split()
        for pid in sorted(pids, key=lambda one: one not in self.holders):
            if not wanted:
                return
            try:
                with os.scandir(f"{PROC}/{pid}/fd") as handles:
                    for handle in handles:
                        target = os.readlink(handle.path)
                        if target.startswith("socket:[") and (inode := int(target[8:-1])) in wanted:
                            self.names[inode] = _text(f"{PROC}/{pid}/comm").strip()
                            self.holders.add(pid)
                            wanted.discard(inode)
            except (OSError, ValueError):
                continue                                # another user's, or it has ended

    def find(self, wanted: dict[str, set[int]], there: set[int]) -> None:
        """wanted: group -> sockets whose program is to be named; there: every socket there is now."""
        self.names = {inode: name for inode, name in self.names.items() if inode in there}
        if len(self.holders) > 2000:                    # ended programs pile up over weeks
            self.holders.clear()
        for group, inodes in wanted.items():
            new = inodes - self.names.keys()
            if new:
                self._look(group, new)
                self.names.update(dict.fromkeys(new, ""))        # looked for once
