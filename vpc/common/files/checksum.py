"""The checksum that says whether a file has arrived whole (contracts 22.6): SHA-256 over the SHA-256 of each block of
4 MiB. In blocks, because a browser can only hash what it holds in memory; the page does the same in `sum.ts`."""

import hashlib
import os
import re
import time

from ..protocol import VpcError

BLOCK = 4 << 20
PIECE = 1 << 20
SHAPE = re.compile(r"[0-9a-f]{64}")
KEPT = 32  # counts that are kept for uploads which may go on


class Sum:
    """Takes the bytes in their order, from hand to hand (add) or from the disk (read). `at`: how many it has seen."""

    def __init__(self):
        self.at = 0
        self._blocks: list[bytes] = []
        self._now = hashlib.sha256()

    def add(self, data) -> None:
        view = memoryview(data)
        while view:
            piece = view[: BLOCK - self.at % BLOCK]
            self._now.update(piece)
            self.at += len(piece)
            view = view[len(piece) :]
            if not self.at % BLOCK:
                self._blocks.append(self._now.digest())
                self._now = hashlib.sha256()

    def read(self, fd: int, upto: int, seconds: float) -> bool:
        """Goes on in the file until the byte `upto`. False: that takes longer, and the next call goes on there."""
        until = time.monotonic() + seconds
        while self.at < upto:
            data = os.pread(fd, min(PIECE, upto - self.at), self.at)
            if not data:
                raise VpcError("failed", "The file got shorter while it was read.")
            self.add(data)
            if time.monotonic() > until:
                break
        return self.at >= upto

    def hex(self) -> str:
        last = [self._now.digest()] if self.at % BLOCK else []
        return hashlib.sha256(b"".join(self._blocks + last)).hexdigest()


def kept(sums: dict, part) -> tuple[Sum, tuple]:
    """(count, its key in `sums`) of an `Upload`. What an earlier try has counted of this very part file is still true:
    only we write into it."""
    found = os.fstat(part.fd)
    key = (found.st_dev, found.st_ino, part.part)
    total = sums.pop(key, None)
    if total is None or total.at > part.offset:
        total = Sum()
    sums[key] = total
    while len(sums) > KEPT:
        del sums[next(iter(sums))]
    return total, key
