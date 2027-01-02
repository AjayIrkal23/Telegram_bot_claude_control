"""GET /dl/<token> (contracts 15, 22.6). One plain file can go on where it broke off (Range); a zip and a file of root
are sent once, from their beginning."""

import asyncio
import hashlib
import os
import re
import stat
from urllib.parse import quote

from aiohttp import web

from ..common.files import unsized
from ..common.protocol import VpcError
from .dispatch import failure
from .env import finished, in_thread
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
    """(first, last) of the Range header, or None: then the whole file. More than one range gets the whole. One that
    begins behind its end cannot be answered."""
    found = re.fullmatch(r"bytes=(\d{1,18})-(\d{0,18})", request.headers.get("Range", ""), re.ASCII)
    return (int(found[1]), min(int(found[2] or size), size - 1)) if found else None


def joined(spans: list[list[int]]) -> list[list[int]]:
    """These [from, to) in their order and without overlaps: a phone loads a large file in several parts at once."""
    whole: list[list[int]] = []
    for first, to in sorted(spans):
        if whole and first <= whole[-1][1]:
            whole[-1][1] = max(whole[-1][1], to)
        else:
            whole.append([first, to])
    return whole


def covered(spans: list[list[int]]) -> int:
    return sum(to - first for first, to in joined(spans))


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

    async def _work(self, sending) -> web.StreamResponse:
        """The row stands: whatever goes wrong from here ends it, and a cut download must not look like a whole one."""
        why = "cut"
        self.token.sending += 1
        try:
            await self.response.prepare(self.request)
            await sending()
            await self.response.write_eof()
            why = None
        except Exception as error:
            if not isinstance(error, (ConnectionError, asyncio.TimeoutError)):
                why = failure(error, self.app.pc, "a download").extra.get("reason") or "cut"
            cut(self.request)
        finally:
            self.token.sending -= 1
            self._ended(why)
        return self.response

    def _ended(self, why: str | None) -> None:
        token = self.token
        # not running: he has stopped it. Still sending: a browser that loads in parts; the last one says how it ended.
        if token.row["state"] != "running" or token.sending:
            return
        if token.path:
            self.book.end(token.row, "done" if token.through else "waiting")
        else:
            self.book.end(token.row, "failed" if why else "done", why)

    # one plain file

    async def _file(self) -> web.StreamResponse:
        token = self.token
        try:
            fd, found = await open_file(token.path)
        except OSError:
            token.until = 0
            return web.Response(status=404, text="This file is not there any more.")
        try:
            size, text = found.st_size, b""
            if not size or token.path.startswith("/sys/"):  # they say 0 or 4096 whatever they hold: only reading tells
                text = await in_thread(unsized, token.path)
                size = len(text)
            seen = f"{found.st_dev} {found.st_ino} {size} {found.st_mtime_ns}".encode() + text
            mark = hashlib.sha256(seen).hexdigest()[:20]
            same = token.mark in (None, mark) and self.request.headers.get("If-Range", f'"{mark}"') == f'"{mark}"'
            part = wanted(self.request, size) if same else None
            if part and part[0] > part[1]:
                return web.Response(status=416, headers={"Content-Range": f"bytes */{size}"})
            if token.through and not (part and part[0]):  # it changed after it was through: that would be a second one
                return web.Response(status=404, text="This link is over. Ask for a new one in the app.")
            first, last = part or (0, size - 1)
            more = {"Accept-Ranges": "bytes", "ETag": f'"{mark}"'}
            if part:
                more["Content-Range"] = f"bytes {first}-{last}/{size}"
            if "sum" in self.request.query and size <= SUMMED:
                whole = Sum()
                if text:
                    whole.add(text)
                else:
                    await in_thread(whole.read, fd, size, float("inf"))
                more |= {"X-Sum": whole.hex(), "Access-Control-Expose-Headers": "X-Sum"}
            self.response = web.StreamResponse(status=206 if part else 200, headers=headers(token.name) | more)
            self.response.content_length = last - first + 1
            if not part or token.mark != mark:  # he begins again, or it is another file: what has left does not count
                token.spans, token.tail = [], False
            elif not token.sending:
                token.spans = joined(token.spans)
            token.spans.append(span := [first, first])
            token.mark, token.size = mark, size
            token.row = self.book.begin(
                token.id, "down", token.name, os.path.dirname(token.path), size, device=token.label
            )

            async def sending() -> None:
                while span[1] <= last:
                    count = min(READ, last + 1 - span[1])
                    data = text[span[1] : span[1] + count] if text else await in_thread(os.pread, fd, count, span[1])
                    if not data:
                        raise VpcError("failed", "The file got shorter while it was sent.")
                    span[1] += len(data)  # before it leaves: a browser that goes on may have had some of it
                    await self._put(data)
                    self.book.move(token.row, covered(token.spans))
                token.tail = token.tail or last == size - 1

            return await self._work(sending)
        finally:
            os.close(fd)

    # a zip, or whatever vpc-root sends

    async def _once(self) -> web.StreamResponse:
        token, size, writer, name, stream = self.token, self.token.size, self.token.writer, self.token.name, None
        if token.root:
            size, writer, stream = await receive(self.app.root, token)
            if size is None and not name.endswith(".zip"):
                name += ".zip"
        self.response = web.StreamResponse(headers=headers(name))
        if size is not None:
            self.response.content_length = size
        token.row = self.book.begin(
            token.id, "down", name, token.folder, size, device=token.label, root=bool(token.root) or None
        )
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
                raise VpcError("failed", "The file changed while it was sent.", {"reason": "changed"})

        try:
            return await self._work(sending)
        finally:
            over = True
            if stream:
                stream.close()  # also when nothing was ever read from vpc-root


async def open_file(path: str) -> tuple[int, os.stat_result]:
    """`opened` in a thread. When the caller is cancelled meanwhile, what was opened is closed again."""
    opening = asyncio.ensure_future(asyncio.to_thread(opened, path))
    try:
        return await finished(opening)
    except asyncio.CancelledError:
        if opening.done() and not opening.exception():
            os.close(opening.result()[0])
        raise


def opened(path: str) -> tuple[int, os.stat_result]:
    """O_NOFOLLOW: the path was resolved when the address was made, so a link there now is something else."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    found = os.fstat(fd)
    if not stat.S_ISREG(found.st_mode):
        os.close(fd)
        raise OSError("not a normal file")
    return fd, found
