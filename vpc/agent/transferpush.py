"""One file on its way from this PC to another one, over the address that the page got there (contracts 22.6)."""

import asyncio
import json
import os

import aiohttp

from ..common.protocol import VpcError
from .env import in_thread
from .transferdown import READ, opened
from .transfersum import Sum

SMALL = 1 << 20  # sent without asking first how much of it is there already
STALL, ANSWER = 90, 330  # seconds in which nothing is taken; seconds for the other PC to compare a large file
GIVE_UP = 600  # seconds in which nothing gets through
LONGEST = 65536  # bytes of an answer
FOR_ALL = ("certificate", "address", "stopped")  # not about this file: no other one will get there either


class Failed(Exception):
    """This file did not get there; the text is the code."""


class Push:
    """tell(done): how many bytes the other PC has."""

    def __init__(self, copy, path: str, address: str, about: dict, tell):
        self.copy, self.path, self.address, self.about, self.tell = copy, path, address, about, tell
        self.clock = copy.app.clock
        self.moved = self.clock.mono()  # when something got through last
        self.at = self.most = 0

    async def run(self) -> int:
        """Returns the size when the file is there, whole and with its name."""
        try:
            self.fd, found = await in_thread(opened, self.path)
        except OSError:
            raise Failed("gone") from None
        try:
            self.size, self.time = found.st_size, found.st_mtime_ns
            return await self._until_there()
        finally:
            os.close(self.fd)

    async def _until_there(self) -> int:
        total, offset, again, wait = None, None if self.size > SMALL else 0, False, 1.0
        while True:
            found = os.fstat(self.fd)
            if (found.st_size, found.st_mtime_ns) != (self.size, self.time):
                raise Failed("changed")  # its size is part of the address, so it needs a new one
            if total is None:
                total = await self._count()
            try:
                status, answer = await self._put(offset, total)
            except aiohttp.ClientConnectorCertificateError:
                raise Failed("certificate") from None
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
                status, answer = 0, {}
            reason = (answer.get("extra") or {}).get("reason") or answer.get("code")
            if status == 200 and "saved" in answer:
                return self.size
            if status == 200 and type(answer.get("offset")) is int and 0 <= answer["offset"] <= self.size:
                asked, offset = offset is None, answer["offset"]
                self._there(offset)
                if asked or offset > self.at_before:
                    wait = 1.0
                    continue
            elif reason == "sum" and not again:
                again, total, offset = True, None, 0  # it was thrown away there: once more from the beginning
                continue
            elif 300 <= status < 400:
                raise Failed("address")
            elif status in (403, 404):
                raise Failed("stopped")  # locked, stopped or switched off there
            elif 400 <= status < 500 and reason != "busy":
                raise Failed(str(reason or "failed")[:20])
            else:
                offset = None  # the line broke: ask how far it came
            if self.clock.mono() - self.moved > GIVE_UP:
                raise Failed("away")
            await self.clock.sleep(wait)
            wait = min(wait * 2, 30.0)

    async def _count(self) -> str:
        total = Sum()
        try:
            while not await in_thread(total.read, self.fd, self.size, 0.5):
                self.moved = self.clock.mono()
        except VpcError:
            raise Failed("changed") from None
        self.moved = self.clock.mono()
        return total.hex()

    def _there(self, offset: int) -> None:
        if offset > self.most or offset == self.size:  # all of it there: the other PC is still counting
            self.most, self.moved = offset, self.clock.mono()
        self.tell(offset)

    async def _put(self, offset: int | None, total: str) -> tuple[int, dict]:
        """offset None: only asks how much is there. The answer is (status, what it says)."""
        self.at = self.at_before = self.size if offset is None else offset
        self.taken = self.clock.mono()

        async def body():
            while self.at < self.size:
                data = await in_thread(os.pread, self.fd, min(READ, self.size - self.at), self.at)
                if not data:
                    raise OSError("the file got shorter")
                yield data  # goes on when the line has taken it
                self.at += len(data)
                self.taken = self.clock.mono()
                self.tell(self.at)

        left = self.size - self.at
        about = self.about | {"sum": "later" if offset is None else total}
        headers = {
            "Origin": self.copy.origin,
            "X-Offset": str(offset or 0),
            "Content-Length": str(left),
            "Content-Type": "application/octet-stream",
        }

        async def ask() -> tuple[int, dict]:
            async with self.copy.http.put(
                self.address, params=about, data=body() if left else b"", headers=headers, allow_redirects=False
            ) as answer:
                text = b""
                async for piece in answer.content.iter_chunked(LONGEST):
                    text += piece
                    if len(text) > LONGEST:
                        break
                try:
                    said = json.loads(text)
                except ValueError:
                    said = {}
                return answer.status, said if isinstance(said, dict) else {}

        asking = asyncio.ensure_future(ask())
        try:
            while not (await asyncio.wait({asking}, timeout=1))[0]:
                if self.at < self.size and self.clock.mono() - self.taken > STALL:
                    raise asyncio.TimeoutError
            return asking.result()
        finally:
            if not asking.done():
                asking.cancel()
                await asyncio.wait({asking})
