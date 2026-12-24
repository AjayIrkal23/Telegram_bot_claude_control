"""GET /dl/<token> (contracts 15, 22.6). One plain file can go on where it broke off (Range); a zip and a file of root
are sent once, from their beginning."""

import asyncio
import hashlib
import os
import re
import stat
from urllib.parse import quote

from aiohttp import web

from ..common.protocol import VpcError
from .dispatch import failure
from .env import in_thread
from .roottransfer import receive
from .transfersum import Sum

STALL = 60  # seconds in which the browser takes nothing
PIECE = 64 * 1024
READ = 256 * 1024
SUMMED = 512 << 20  # up to here the sum is made before the first byte, for a page that asks for it


def headers(name: str) -> dict:
    quoted = quote(name.encode("utf-8", "replace"), safe="")
    return {
        "Content-Disposition": f"attachment; filename*=UTF-8''{quoted}",
        "Cache-Control": "no-store",
        "Content-Type": "application/octet-stream",
    }


def cut(request) -> None:
    """Ends the connection; its handler is cancelled by that, and a thread that waits for the browser wakes up."""
    if request.transport:
        request.transport.abort()


def wanted(request, size: int) -> tuple[int, int] | None:
    """(first, last) of the Range header, or None: then the whole file. More than one range is answered with the whole."""
    found = re.fullmatch(r"bytes=(\d{1,18})-(\d{0,18})", request.headers.get("Range", ""), re.ASCII)
    if not found:
        return None
    first, last = int(found[1]), min(int(found[2] or size), size - 1)
    if first > last:
        raise web.HTTPRequestRangeNotSatisfiable(headers={"Content-Range": f"bytes */{size}"})
    return first, last


class Down:
    def __init__(self, transfers, request, token):
        self.app, self.book, self.request, self.token = transfers.app, transfers.book, request, token
        self.sent = 0
        self.response: web.StreamResponse | None = None

    async def run(self) -> web.StreamResponse:
        return await (self._file() if self.token.path else self._once())

    async def _put(self, data) -> None:
        for start in range(0, len(data), PIECE):
            piece = data[start : start + PIECE]
            await asyncio.wait_for(self.response.write(piece), STALL)
            self.sent += len(piece)

    async def _work(self, sending, goes_on: bool) -> web.StreamResponse:
        """Whatever goes wrong now, the answer has begun: a cut download must not look like a whole one."""
        token, whole = self.token, False
        try:
            await sending
            await self.response.write_eof()
            whole = True
        except Exception as error:
            if not isinstance(error, (ConnectionError, asyncio.TimeoutError)):
                failure(error, self.app.pc, "a download")
            cut(self.request)
        finally:
            if token.row and token.row["state"] == "running":
                state = "done" if whole and not goes_on else "waiting" if token.path else "failed"
                self.book.end(token.row, state, None if state != "failed" else "cut")
        return self.response

    # one plain file

    async def _file(self) -> web.StreamResponse:
        token = self.token
        try:
            fd, found = await in_thread(opened, token.path)
        except OSError:
            token.until = 0
            return web.Response(status=404, text="This file is not there any more.")
        try:
            size = found.st_size
            mark = hashlib.sha256(f"{found.st_dev} {found.st_ino} {size} {found.st_mtime_ns}".encode()).hexdigest()[:20]
            same = token.mark in (None, mark) and self.request.headers.get("If-Range", f'"{mark}"') == f'"{mark}"'
            part = wanted(self.request, size) if same else None
            if token.through and not (part and part[0]):  # it changed after it was through: that would be a second one
                return web.Response(status=404, text="This link is over. Ask for a new one in the app.")
            first, last = part or (0, size - 1)
            more = {"Accept-Ranges": "bytes", "ETag": f'"{mark}"'}
            if part:
                more["Content-Range"] = f"bytes {first}-{last}/{size}"
            if "sum" in self.request.query and size <= SUMMED:
                whole = Sum()
                await in_thread(whole.read, fd, size, float("inf"))
                more |= {"X-Sum": whole.hex(), "Access-Control-Expose-Headers": "X-Sum"}
            self.response = web.StreamResponse(status=206 if part else 200, headers=headers(token.name) | more)
            self.response.content_length = last - first + 1
            token.mark = mark
            token.row = self.book.begin(
                token.id, "down", token.name, os.path.dirname(token.path), size, device=token.label
            )
            await self.response.prepare(self.request)

            async def sending() -> None:
                at = first
                while at <= last:
                    data = await in_thread(os.pread, fd, min(READ, last + 1 - at), at)
                    if not data:
                        raise VpcError("failed", "The file got shorter while it was sent.")
                    await self._put(data)
                    at += len(data)
                    self.book.move(token.row, max(at, token.row["done"]) if part else at)
                token.through = token.through or last == size - 1

            return await self._work(sending(), goes_on=last != size - 1)
        finally:
            os.close(fd)

    # a zip, or whatever vpc-root sends

    async def _once(self) -> web.StreamResponse:
        token, size, writer, name = self.token, self.token.size, self.token.writer, self.token.name
        if token.root:
            size, writer = await receive(self.app.root, token)
            if size is None and not name.endswith(".zip"):
                name += ".zip"
        self.response = web.StreamResponse(headers=headers(name))
        if size is not None:
            self.response.content_length = size
        token.row = self.book.begin(
            token.id, "down", name, token.folder, size, device=token.label, root=bool(token.root) or None
        )
        await self.response.prepare(self.request)
        loop, over = asyncio.get_running_loop(), False

        async def put(data: bytes) -> None:
            await self._put(data)
            self.book.move(token.row, self.sent)

        def write(data: bytes):
            """In the event loop: to be awaited. In a thread: returns when the browser has taken it."""
            if over:
                raise ConnectionResetError("the download is over")
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                return asyncio.run_coroutine_threadsafe(put(data), loop).result()
            return put(data)

        async def sending() -> None:
            await writer(write)
            if size is not None and self.sent != size:
                raise VpcError("failed", "The file changed while it was sent.")

        try:
            return await self._work(sending(), goes_on=False)
        finally:
            over = True


def opened(path: str) -> tuple[int, os.stat_result]:
    """O_NOFOLLOW: the path was resolved when the address was made, so a link there now is something else."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    found = os.fstat(fd)
    if not stat.S_ISREG(found.st_mode):
        os.close(fd)
        raise OSError("not a normal file")
    return fd, found
